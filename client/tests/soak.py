"""Bounded real-client soak; run in Linux: python3 soak.py SERVER SECONDS."""
import json
import os
from pathlib import Path
import sys
import threading
import time
import gc
import tracemalloc

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'server/tests')]
from network_smoke import server
from client.network import NetworkClient
from client.model import GameState


def resources(pid):
    base = Path(f'/proc/{pid}')
    status = dict(line.split(':', 1) for line in (base / 'status').read_text().splitlines() if ':' in line)
    result = dict(fds=len(list((base / 'fd').iterdir())), threads=int(status['Threads']),
                rss_kib=int(status['VmRSS'].split()[0]))
    if pid == os.getpid() and tracemalloc.is_tracing():
        result['python_kib'] = tracemalloc.get_traced_memory()[0] // 1024
    return result


duration = int(sys.argv[2])
if os.environ.get('SOAK_TRACE'):
    tracemalloc.start()
    trace_baseline = tracemalloc.take_snapshot()
clients = []
states = [GameState() for _ in range(16)]
pairs = [dict(stage='login', rounds=0, dropped=False, next_at=0) for _ in range(8)]
samples = []
restores = 0
rejected_during_loss = 0
recoveries = [0] * 16
with server(settings=dict(max_players=32, lobbies_count=8)) as (port, process):
    baseline = resources(process.pid)
    try:
        for i in range(16):
            client = NetworkClient('127.0.0.1', port)
            clients.append(client)
            client.start(f'soak{i}', 'test-only', f'Soak {i}', True)
        started = time.monotonic()
        next_sample = started
        last_progress = started
        last_total = 0
        while time.monotonic() - started < duration:
            now = time.monotonic()
            assert process.poll() is None
            for i, client in enumerate(clients):
                assert client.fatal_error is None, client.fatal_error
                for event in client.drain_events():
                    assert event.kind != 'error', event
                    if event.kind == 'status':
                        status = event.data['state']
                        assert status not in ('manual', 'auth_error'), event
                        if status in ('connected', 'reconnecting'):
                            states[i].turn = None
                            states[i].pending_move = None
                        restores += bool(event.data.get('restored'))
                        recoveries[i] += bool(event.data.get('restored'))
                    elif event.kind == 'frame':
                        frame = event.data['event']
                        if frame.kind == 'ack' and not frame.data['success']:
                            pair = pairs[i // 2]
                            assert (frame.data['message'] == 'GAME_NOT_STARTED' and
                                    now - pair.get('dropped_at', -100) < 3), frame
                            rejected_during_loss += 1
                        states[i].apply(frame)
            for p, pair in enumerate(pairs):
                a, b = 2*p, 2*p+1
                left, right = clients[a], clients[b]
                x, o = states[a], states[b]
                room = f'Lobby{p+1}'
                if pair['stage'] == 'login' and left.connected and right.connected and now >= pair['next_at']:
                    assert left.join_room(room)
                    pair['stage'] = 'joining_left'
                elif pair['stage'] == 'joining_left' and x.room_name == room:
                    assert right.join_room(room)
                    pair['stage'] = 'joining'
                elif pair['stage'] == 'joining' and x.room_name == room and o.room_name == room:
                    assert left.ready() and right.ready()
                    pair['stage'] = 'game'
                    pair['dropped'] = False
                elif pair['stage'] == 'game':
                    if x.result and o.result and x.room_name == o.room_name == 'GENERAL':
                        assert x.result == 'Победа' and o.result == 'Победил X', (x.result, o.result)
                        pair['rounds'] += 1
                        pair['stage'] = 'login'
                        pair['next_at'] = now + .6
                        continue
                    if pair['rounds'] % 3 == 0 and not pair['dropped'] and x.board[9][0] == 'X':
                        with left._lock:
                            if left._socket:
                                import socket
                                left._socket.shutdown(socket.SHUT_RDWR)
                        pair['dropped'] = True
                        pair['dropped_at'] = now
                        pair['wait_recovery'] = recoveries[a] + 1
                        continue
                    if pair['dropped'] and (recoveries[a] < pair['wait_recovery'] or
                                           x.turn is None or x.phase != 'ACTIVE' or o.phase != 'ACTIVE'):
                        continue
                    for client, state, row in ((left, x, 9), (right, o, 8)):
                        if not client.connected or not state.is_my_turn() or state.pending_move is not None:
                            continue
                        column = next((c for c in range(5) if state.board[row][c] is None), None)
                        if column is not None and client.move(row, column):
                            state.set_pending_move(row, column)
            total = sum(p['rounds'] for p in pairs)
            if total != last_total:
                last_total, last_progress = total, now
            assert now - last_progress < 20, ('no game progress', pairs)
            if now >= next_sample:
                sample = dict(seconds=round(now-started, 1), games=total, restores=restores,
                              server=resources(process.pid), client=resources(os.getpid()))
                samples.append(sample)
                print(json.dumps(sample), flush=True)
                next_sample = now + 30
            time.sleep(.01)
    finally:
        for client in clients:
            client.close()
        for client in clients:
            client._thread.join(4)
            assert not client.running, 'client thread leaked'
    time.sleep(.5)
    final = dict(server=resources(process.pid), client=resources(os.getpid()), python_threads=threading.active_count())
    assert final['server']['fds'] <= baseline['fds'], (baseline, final)
    assert final['python_threads'] == 1, final
    result = dict(duration=duration, games=sum(p['rounds'] for p in pairs), restores=restores,
                  rejected_during_loss=rejected_during_loss,
                  baseline=baseline, final=final, samples=samples)
    if tracemalloc.is_tracing():
        gc.collect()
        print('TRACE', '\n'.join(str(stat) for stat in tracemalloc.take_snapshot().compare_to(trace_baseline, 'lineno')[:15]), flush=True)
    filename = f'soak-{duration}-trace-result.json' if tracemalloc.is_tracing() else f'soak-{duration}-result.json'
    output = ROOT / 'server/build/extended-audit'
    output.mkdir(parents=True, exist_ok=True)
    (output / filename).write_text(json.dumps(result, indent=2))
    print('PASS SOAK', json.dumps({k:v for k,v in result.items() if k != 'samples'}), flush=True)
