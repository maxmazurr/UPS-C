# Notebook edition — Python client prototype

## Запуск

- `python -m pip install -r client/requirements.txt`: CustomTkinter 6.0.0 и Pillow 12.3.0. Pillow нужен для прозрачных PNG и кэшируемого изменения размера.
- `client/run-preview.bat`, `python client/preview.py` и `python client/app.py` открывают **онлайн-клиент** с главным меню. **Play → Your name → Play → Rooms → Join → Ready → партия**. Регистрация и пароль не нужны. Если соединение уже установлено, Play открывает комнаты или возвращает в текущую серверную игру. Само нажатие Play в меню не открывает сокет. Английский интерфейс; сервер определяет состояние игры. Гостевой вход требует пересобранного сервера с командой 07.
- `python client/preview.py --demo`: отдельный локальный стенд рисунков без сокетов. `PaperPreview` используется только этим режимом и графическими тестами; обычный запуск использует `TicTacToeApp`. В стенде Menu / Rooms / Play сохраняют текущие рисунки, Play/New game начинают пустой лист, Browse rooms показывает примеры комнат.
- Windows launcher выбирает venv текущего checkout, затем соседнего резервного `TicTacToe-master`, затем `py -3`. В выбранном окружении должны быть установлены обе зависимости.

## Оформление и UX

- Тонкая почти белая **тетрадная бумага**, светло-голубая клетка отдельным Canvas-слоем, тёмно-синие чернила. Заголовки/бумажные кнопки — Segoe Print; поля и пояснения — обычный читаемый шрифт. Поле остаётся 10 × 10; пример пользователя использован как направление оформления с меньшим количеством декора.
- На экране входа одно поле Your name и кнопка Play. Адрес/порт раскрываются через Server settings. Enter отправляет форму, настройки и черновик имени сохраняются при переходе через Menu. Некорректный порт открывает настройки автоматически. Change name заменяет Switch account; пароль/регистрация удалены из GUI.
- `client/paper_ui.py`: `PaperAssets` один на Tk root, ограниченный кэш 32 вариантов; `PaperPanel` рисует статичную фактуру на существующем CTk canvas. `PaperButton` сохраняет CTkButton API, рисует живой синий текст над рваной бумагой с бледной клеткой. Края имеют заметную глубину в пикселях UI; синий прямоугольник и обводка убраны. Три кэшированных спрайта: обычный, приподнятый с тенью для наведения/выбора, прижатый для нажатия. Основное действие подчёркнуто, выбранная вкладка имеет дополнительный постоянный чернильный штрих; клавиатурный фокус — отдельный карандашный штрих под надписью. Стандартная высота 52 px, шрифт 16; Enter/Space активируют кнопку, disabled пропускается при Tab. Реакции событийные, таймеров у кнопок нет. `PaperChoices` использует такие же бумажные кнопки для входа/регистрации и движения; сохраняет set/get/disabled, программный set не вызывает действие.
- Главное меню строится в `TicTacToeApp`: композиция шириной 640 логических px объединяет название и действия без рамки и отверстий. Подписи Notebook edition, правила 10 × 10 / five in a row и инструкция Sign in, choose a room, and play online из меню удалены; однотипная подпись правил убрана из формы входа. Play выше и шире вторичной кнопки Server settings (64 против 52 px). Название не дублируется в шапке меню; индикатор соединения находится на одной строке с навигацией. Menu возвращает на главный лист с сохранением черновика входа; Rooms доступна после подключения и меняется на Game при наличии комнаты. Server settings открывает поля сервера до подключения; при установленном соединении доступно Switch account. Три размера текста задаются в `paper_ui.py`: HEADING_SIZE=28, ACTION_SIZE=16, BODY_SIZE=14; рукописный для заголовков/действий, обычный для статусов, пояснений и полей. Компактные переключатели используют 14 px.
- Заголовок окна — **Tic Tac Toe**. Шапка и основная область — PaperPanel с тетрадной сеткой на всю ширину окна, без кремового внешнего поля; отступы перенесены к содержимому. Индикатор соединения показывает **Offline / Connecting / Online / Reconnecting** текстом и статичной цветной точкой. Online появляется после успешной серверной аутентификации. Явный --demo имеет заголовок Drawing demo и статус **Offline · Local play · two players**. Ошибка входа/порта и выход сбрасывают Online; позднее closed не затирает ручной режим Reconnect. Новых зависимостей и таймеров для этого оформления нет.
- `client/assets/paper/texture.png`, `torn-strip.png`: сгенерированные PNG, без запечённого текста/сетки. Оригинальные результаты сохранены вне репозитория, поставляемые копии лежат в assets. Подробности: `client/assets/paper/README.md`.
- Серверные коды ошибок переводятся только при показе (`SERVER_MESSAGES` в app.py); исходное `notice`, протокол и модель не меняются. Результаты модели также переводятся на границе UI. Английскими сделаны человеческие сетевые ошибки.
- Боковая игровая панель сохраняет ширину при смене статуса; это предотвращает повторную сборку поля и прерывание анимации хода.
- Игровая компоновка центрирована. Базовые размеры: Canvas 400 × 400, боковая панель 290 × 510, зазор 24 px, навигация 120 × 52, действия 52–54 px. При расширении окна общий масштаб увеличивается пропорционально ширине/высоте относительно 1120 × 790, от 1 до 2; шрифты, меню, кнопки и Canvas растут вместе. Пересчёт только после изменения размера, с задержкой 100 мс. Карточка статуса показывает X/O, правило Five in a row находится над доской. Длинные имена сокращаются только при показе. Проверены небольшие окна и 1920 × 1080.
- **F11** включает/выключает полный экран; **Esc** возвращает в окно. Прежняя геометрия восстанавливается, отдельной кнопки нет. После смены масштаба снимается временное ограничение размера CustomTkinter, мешающее быстрому входу в fullscreen.

## Отрисовка и нагрузка

- `client/paper_board.py`: отдельный сохранённый слой фактуры/сетки, обновление изменённых клеток, статичная подсказка при наведении. Фактура — один bitmap вместо 230 отдельных волокон.
- Подтверждённый ход рисуется за 320 мс, до 30 кадров/с. Первичная загрузка, RESTORE и изменение размера сразу показывают готовые фигуры.
- **On move** по умолчанию: короткое дрожание последней фигуры, таймер прекращается через 1,55 с от начала хода. **Always**: 5 переключений/с между четырьмя кэшированными контурами. **Off**: без движения.
- После подтверждённой победы линия за 500 мс перечёркивает всю выигравшую последовательность по горизонтали, вертикали или диагонали; при одиночном последнем ходе ждёт его 320 мс рисования. Используется тот же ограниченный графический таймер. Off/восстановление/изменение размера показывают готовую линию; новая партия удаляет её, ничья не рисует линию.
- В сетевой игре результат остаётся на доске 1,2 с перед возвращением в Rooms. UI сохраняет только снимок доски: модель сразу принимает серверный GENERAL и очищает состояние. Таймер результата отменяется при смене экрана/закрытии. Сервер и протокол не менялись.
- Скрытие/сворачивание, уход со страницы и закрытие отменяют графический таймер, принадлежащий Tk root. Статичные бумага, сетка, кнопки и рисунки не имеют циклов перерисовки. Пользовательские `client/assets/x.png` / `o.png` поддерживаются.

## Проверка — 2026-10-13

```text
python -m unittest discover -s client/tests -v
python -m unittest client.tests.gui_regression client.tests.paper_board_checks client.tests.paper_ui_checks -v
python client/tests/paper_benchmark.py
python client/tests/gui_smoke.py /path/to/TicTacToeServer
```

27 unit + 12 прежних GUI + 6 поля + 9 paper UI checks прошли. Новые проверки: fullscreen с возвратом геометрии, пропорциональные размеры меню/доски в 1920 × 1080 и 900 × 690, кэшированные состояния бумажки без заливки, четыре направления победы, остановка/очистка линии, отсутствие линии при ничьей, сохранение результата при END → GENERAL в одном пакете. Прежние формы, длинные имена, клавиатура и индикатор соединения проверены. Реальный C-server GUI smoke прошёл, включая наличие линии перед автоматическим возвратом в Rooms, восстановление соединения и Offline при выходе/ошибке входа.

Ранний короткий замер до последней доработки: Always на 100 фигурах 6,75% одного ядра. Новый замер прерван закрытием тестового окна, поэтому текущие проценты CPU не подтверждены. Кнопки используют кэш, resize пересчитывается по событию, победная анимация ограничена временем; постоянных таймеров для этих реакций нет. Пользователь остановил ручную проверку физическим Escape; дальнейших Computer Use вызовов не было. Итоговый внешний вид после последней правки не проверен вручную, геометрия и действия проверены тестами Tk.

Перед началом изменений: `../backups/UPS-C-before-minimal-game-ui-20261013-113900-UTC.zip`. Перед дополнительным оформлением кнопок/индикатора: `../backups/UPS-C-before-minimal-game-ui-20261013-120858-UTC.zip`. В каждой копии **30 файлов сверены SHA-256**. Прежние локальные изменения сохранены; изменения остаются локальными, без коммита.

Следующие копии перед fullscreen/линией и перед состояниями бумажки: `../backups/UPS-C-before-minimal-game-ui-20261013-141713-UTC.zip` и `../backups/UPS-C-before-minimal-game-ui-20261013-143143-UTC.zip`, также по 30 SHA-256-проверенных файлов.

## Уточнение композиции и онлайн-сценария — 2026-10-15

Меню перенесено из локального стенда в настоящий клиент. Обычный запуск открывает онлайн-сценарий с кнопкой Play; локальный стенд запускается только с --demo. Ширина листа меню увеличена с 440 до 640 логических px и учитывается существующим масштабированием; сохранены рваная бумага, кэшированные состояния и ограниченные анимации. Новых зависимостей и таймеров нет.

Проверено: 27 unit + 12 GUI regression + 6 board + 11 paper UI checks (56). Два новых сценария сначала воспроизвели отсутствие онлайн-меню, затем прошли: Play до аутентификации, сохранение формы, настройки сервера, комнаты после входа, возврат в существующую серверную игру и размещение шапки в 900 × 690. Реальный C-server GUI smoke прошёл от Menu/Play через регистрацию, комнаты, готовность, ходы, восстановление соединения, победу, повторный вход в комнату и выход из аккаунта.

Композиция листа просмотрена до последнего уточнения онлайн-сценария. Финальный ручной просмотр остановлен пользователем физическим Escape; последующих Computer Use вызовов не было. Нового замера CPU нет. Копии перед изменениями: `../backups/UPS-C-before-minimal-game-ui-20261015-075325-UTC.zip` и перед переносом меню в онлайн-клиент `../backups/UPS-C-before-minimal-game-ui-20261015-080012-UTC.zip`; в каждой проверено SHA-256 для 30 файлов. Изменения локальные, без коммита.

## Поэтапное упрощение — 2026-10-17, этап 1

По запросу пользователя этапы показываются отдельно и следующий начинается после его оценки. На первом этапе удалены вспомогательные подписи меню и Edition из заголовка, кремовое внешнее поле, рамка/отверстия центральной композиции. Шапка и тело заполняют окно тетрадной бумагой; у навигации сохранены внутренние отступы. PaperPanel рисует сетку от нулевой координаты, чтобы края соседних областей не оставляли пустой полосы. Сетка и размеры шапки используют прежнее масштабирование; новых зависимостей и таймеров нет.

23 существующие paper UI / GUI regression проверки прошли, включая 900 × 690, масштабирование, fullscreen, навигацию и форму входа; git diff --check чистый. Открыто отдельное окно первого этапа, просмотрена форма входа. Во время показа пользователь начал взаимодействовать с окном, дальнейшее управление прекращено. Запрошена оценка основы; оформление бумажных кнопок с внутренней синеватой полосой относится к следующему этапу и пока не менялось. Копия перед этапом: `../backups/UPS-C-before-minimal-game-ui-20261017-111815-UTC.zip`, 30 файлов SHA-256 проверены.

## Гостевой вход — 2026-10-17

По согласованному сценарию регистрация/пароль удалены из GUI. Экран Play содержит
Your name, бумажную Play и раскрываемые Server settings; настройки/черновик имени
сохраняются через Menu. Состояние Online соответствует подтверждённой гостевой
сессии. Занятое имя даёт понятную ошибку с предложением выбрать другое.

`client/session.py` сохраняет одну гостевую личность в `~/.tictactoe/session.json`:
сервер, порт, имя и случайный 256-битный ключ. Сохранение атомарное и выполняется
до первого запроса, чтобы потеря ответа не блокировала повторный вход. Ключ не
отображается и не логируется. Команда 07 принимает имя/ключ; сервер использует
существующие ограничения, паузу и восстановление. Гостевая запись освобождается
после 120 с отключения; старые команды 00/01 сохранены для совместимости.

Проверено: 30 unit, 23 GUI/paper UI, 14 CTest с ASan/UBSan; реальные Linux workers
и Windows GUI прошли гостевой вход, игру, автоматический реконнект и полный
перезапуск клиента с восстановлением из сохранённого ключа. Повтор GUI smoke после
очистки тестовых Tk-таймеров прошёл без предупреждений. Основной server/build
пересобран. Новых зависимостей/таймеров нет; новый CPU-замер не проводился.
Экран входа просмотрен в реальном окне 1120 × 790 и оставлен для оценки пользователя;
демо использует отдельный сервер/временный файл сессии. Дальнейшая визуальная
переработка кнопок ожидает оценки. Копия до изменений:
`../backups/UPS-C-before-guest-entry-20261017-113307-UTC.zip`, 72 файла SHA-256 проверены.

## Чистая бумага на кнопках — 2026-10-17

Из общей отрисовки `PaperAssets._torn_piece` убраны голубая сетка и наложение
`torn-strip.png`, которое создавало холодную внутреннюю полосу. Все `PaperButton`,
включая главные действия, вкладки и переключатели, используют исходную светлую
бумажную фактуру с рваным контуром и нейтральной тенью. Исходный спрайт сохранён
как референс. Наведение/нажатие меняют положение бумажки и подчёркивание надписи;
кэш состояний и отсутствие постоянных таймеров сохранены.

11 существующих paper UI checks прошли; `git diff --check` чистый. Обновлённая
форма Play просмотрена в окне 1120 × 790: внутренней синеватой полосы больше нет.
Оставлено отдельное окно для оценки внешнего вида с временным файлом сессии;
демонстрационный сервер для этого просмотра не запускается. Копия перед правкой:
`../backups/UPS-C-before-neutral-paper-buttons-20261017-115114-UTC.zip`,
6 файлов, включая исходные изображения и контекст Obsidian, сверены SHA-256.

## Анимация бумажных кнопок — 2026-10-17

Все `PaperButton` (основные действия, вкладки, кнопки комнат и переключатели)
получили общий цикл из трёх слегка различающихся рваных контуров при наведении,
140 мс на кадр. Текст во время цикла неподвижен. Изображения заранее кэшируются
по размеру и удерживаются кнопкой; на кадре меняется только ссылка на изображение.
Постоянной анимации у ненаведённых кнопок нет. Таймер отменяется при уходе курсора,
нажатии, отключении кнопки, скрытии экрана, сворачивании и уничтожении виджета.

Мягкая нейтральная тень теперь одинакова для всех кнопок в одном состоянии.
Главное действие больше не имеет постоянно приподнятой бумажки: акцент остаётся
в размере и подчёркивании. В игровом блоке настройка называется Animation;
Off отключает также цикл бумажки, сохраняя статический отклик на наведение.

Проверено: 25 paper UI / GUI regression checks, включая два новых сценария
кадров/очистки таймеров, сначала воспроизведших отсутствие цикла. Ошибка владения
Tk-таймером при общей очистке исправлена: таймер регистрируется на корневом окне,
как у PaperBoard, и отменяется кнопкой до уничтожения. Просмотрены форма Play
и главное меню в обновлённом окне 1120 × 790; окно оставлено для оценки эффекта.

Короткие замеры реального меню (по 3 с, проценты одного ядра): покой 0,52%,
одна наведённая кнопка 0,52%, после ухода 0,00%; свёрнутое окно за 1 с — 0,00%.
Это короткие округлённые выборки, не гарантия постоянного CPU. Три кадра и Canvas
элементы переиспользуются; ошибок Tk не было, Off и сворачивание остановили таймер.
Новых зависимостей нет. Копия до правок:
`../backups/UPS-C-before-paper-hover-loop-20261017-115945-UTC.zip`,
8 файлов сверены SHA-256.

## Бумажные поля ввода — 2026-10-17

Имя, адрес сервера и порт теперь используют общий `PaperEntry` из `paper_ui.py`:
рваная светлая бумага, мягкая тень, рукописный красный текст и курсор, красное
подчёркивание при фокусе. Прежняя прямоугольная синяя рамка удалена. Поле высотой
56 логических px оставляет место бумажным краям: редактор центрируется по высоте
с отступами, вместо растяжения почти вплотную к границе Canvas. Порт расширен
до 112 px для пяти цифр рукописного шрифта.

`PaperEntry` наследует CTkEntry и сохраняет настоящий Tk Entry, StringVar,
редактирование, выделение, Tab/Enter и disabled. Статическая подложка берётся
из общего кэша; фон редактора совпадает со средним цветом фактуры. Новых таймеров
и зависимостей нет. Отдельный сценарий проверяет внутренние отступы на масштабах
1, 1.15, 1.5 и 2, затем ввод/выделение, блокировку, Tab и Enter. Сначала проверка
воспроизвела недостаточный отступ прежнего поля (1 px), затем прошла.

26 paper UI / GUI regression checks прошли; после уточнения disabled/focus
повторно прошёл сценарий полей. Форма с открытыми настройками просмотрена в окне
1120 × 790, края полей целиком видны. Оставлено отдельное окно `paper fields`
с примером Player и временным файлом сессии, без подключения к серверу.
Исходное минимизированное окно пользователя не закрывалось. Копия до изменений:
`../backups/UPS-C-before-paper-entry-fields-20261017-121344-UTC.zip`,
8 файлов сверены SHA-256.

### Внутренняя тень полей — 2026-10-17

Все `PaperEntry` используют вариант `strip-entry`: мягкая нейтральная внутренняя тень
повторяет рваный край бумаги, немного глубже сверху и слева. Тень обрезается маской
бумаги и сохраняется в общем кэше по размеру; новых таймеров и обработки при вводе нет.
Проверки редактирования/масштабирования и общего кэша прошли (2 сценария).
Раскрытая форма с именем, адресом и портом просмотрена в окне 1120 × 790.
Копия до правок: `../backups/UPS-C-before-input-inner-shadow-20261017-122331-UTC.zip`,
8 файлов сверены SHA-256.

### Рваные центральные листы — 2026-10-20

Меню и форма Play используют `PaperPanel(torn=True)`: вариант `strip-sheet`
общего генератора с мягкой тенью по рваной маске. Размывается та же маска, затем
поверх кладётся фактура. Вокруг листа Canvas продолжает клетки родительского фона
с учётом координат; обычные панели и размещение элементов сохранены. Тени всех
PaperButton немного усилены; прежние три кадра наведения и внутренняя тень полей
сохранены. Новых зависимостей и таймеров нет, изображения кэшируются по размеру.

Новая проверка прозрачных краёв/мягкой тени, совпадения клеток после перемещения
и повторного использования bitmap прошла. Из 27 UI/GUI проверок 26 прошли сразу,
одна проверка Tab потеряла фокус; её отдельный повтор прошёл. Меню просмотрено
в реальном окне 1120 × 790. Визуальная проверка формы Play не завершена:
пользователь остановил Computer Use физическим Escape. Предпросмотр оставлен.
Архив до правок `../backups/UPS-C-before-torn-menu-sheets-20261020-211349-UTC.zip`,
8 файлов сверены SHA-256. Установочные архивы от 18 октября не пересобирались.

### Menu composition — 2026-10-20

The main torn sheet is 520 logical pixels wide, with a centered title and two equal-width paper buttons. Play remains taller and underlined; consistent 48 px side/bottom padding keeps the torn edge clear. The sheet sits at 44% of body height; the demo uses the same anchor. Existing scaling verification now includes a tall window, title/button alignment and card bounds.

Verification: 27/27 paper UI and GUI regression checks passed; git diff --check clean. Manual visual inspection of the updated window was interrupted by the user's physical Escape key; no further Computer Use. Pre-edit backup: ../backups/UPS-C-before-menu-composition-20261020-212327-UTC.zip (9 files verified by SHA-256).

### Paper connection status and rooms — 2026-10-21

Connection state is a compact torn-paper note: handwritten status, colored dot and ordinary readable connection details. Room browser and reusable room rows use cached torn sheets/shadows; room name and players sit together, with a separate Open / 1 spot left / Playing / Full state and Join action. Offline controls stay disabled; long names remain bounded. Removed the room instruction subtitle and rectangular borders. Game turn/waiting status uses paper instead of a blue box, with compact spacing that keeps animation controls visible at900×690.

Timeout notices now explain the lost connection and Reconnect action, in red pen on a paper note. Empty notices disappear; successful authentication clears the old error. Login/game errors also use red handwriting. PaperPanel follows CTkFrame's canvas-exists guard when late Configure events arrive during teardown. No new dependencies or recurring timers; row/snapshot/image caches retained.

Windows verification:30 client unit tests,14 GUI regressions and15 paper UI checks passed; new regressions cover timeout recovery without rebuilding rooms and header bounds with a32-character name. Online room browser visually inspected at1120×790. Further visual review stopped by the user's physical Escape; sample-only review windows cleaned up, existing real clients retained. Linux runtime was not rerun for this change. Additional Gemini read-only review failed429 Too Many Requests. Pre-edit backup: ../backups/UPS-C-before-paper-lobby-20261021-202304-UTC.zip,6 files CRC/SHA-256 verified.

Updated transferable Linux/Windows bundles are in `dist/paper-ui-2026-10-21/`, built with `python packaging/build_release.py --output dist/paper-ui-2026-10-21 --version 2026-10-21`. Existing archives in dist/ are retained. `python packaging/test_release.py -v` passed its bundle/resource/checksum check. Reinstall the Linux bundle with `bash install-linux.sh`; restart an existing Windows client to load the new UI.

### Stable resizing and compact game controls — 2026-10-21

Window resizing now changes only the available square board size (320–560 logical pixels). Fonts, paper buttons and cards retain their normal size; native Canvas geometry follows the actual CTk/DPI scale only. A 100 ms Configure debounce remains, with a close guard preventing callbacks from being scheduled during destruction. This supersedes the earlier window-dependent global scaling.

The game sidebar is a 300 px torn sheet anchored at the top, sized to its visible content. Turn status, game actions and animation choices share consistent margins. Empty opponent/notice rows collapse; meaningful online readiness, opponent and reconnect information remains. Removed the demo's "Click an empty square / Take turns on the same device" text and stopped its header status from stretching across the window.

Windows verification: 16 paper UI, 14 GUI regression and 30 client unit checks passed. The new regression failed before the fix and covers repeated small/large/tall sizes, actual maximize/restore, stable button fonts/heights, square board bounds and compact sidebar. The game screen was visually inspected in a real 1120×790 window. No new dependencies or recurring timers; Linux runtime was not rerun. Independent Gemini review was unavailable (429 Too Many Requests).

Fresh Linux/Windows bundles: `dist/stable-layout-2026-10-21/`, built with `python packaging/build_release.py --output dist/stable-layout-2026-10-21 --version 2026-10-21`; `python packaging/test_release.py -v` passed. Reinstall on Linux with `bash install-linux.sh`. Pre-edit backup: `../backups/UPS-C-before-stable-resize-20261021-203953-UTC.zip` (6 files CRC/SHA-256 verified).

### Header title removed — 2026-10-21

Removed the header's rectangular Tic Tac Toe Canvas and its X/O decoration on every real-client and demo page, including obsolete scaling and navigation references. Connection status and paper navigation remain; the central main-menu title is retained. All16 paper UI checks passed, including navigation and resize roundtrips; git diff --check clean. Gemini independent review unavailable429. Pre-edit backup: `../backups/UPS-C-before-remove-header-title-20261021-204954-UTC.zip` (5 files CRC/SHA-256 verified). The bundles in `dist/stable-layout-2026-10-21/` were refreshed with this change.

### One-row header — 2026-10-21

Status is always at the upper left, followed immediately by paper navigation and connection actions. The flexible grid space is after the buttons; 24 px outer margin, 12 px status/action gap and consistent vertical centering replace the empty first row and the large intervening space. Connection details keep their180px wrap on every page. The demo shares the same arrangement. No new dependency or timer. All14 GUI and16 paper UI checks passed, including long names across Menu/Login/Rooms/Game and small/large window roundtrips; the new spacing regression failed before the fix. Gemini independent review unavailable429. Backup: `../backups/UPS-C-before-unified-header-20261021-205441-UTC.zip` (5 files CRC/SHA-256 verified). `dist/stable-layout-2026-10-21/` bundles refreshed.

### Bounded paper room browser — 2026-10-21

Rooms now uses a centered torn sheet capped at920×640 logical px with48px total safe inset. It fits through the existing debounced layout; controls and fonts retain their size. The native CTkScrollableFrame is retained as room_scroll; its content is the textured PaperPanel room_list, whose minimum height follows the native viewport. The texture therefore covers the empty area below rows as well as scrolling content. Row/snapshot caching and native wheel/scrollbar behavior remain. Changes to the set of rooms reset the scroll position before updating content, avoiding stale offscreen geometry when a scrolled list shrinks; player/status updates retain position. No new dependencies or recurring timers.

Windows14 GUI+17 paper UI checks passed. New regression failed before implementation and covers900×690,1120×790,1920×1080,1280×1350, actual maximize/restore, texture coverage,32-room scrolling and clearing the list. git diff --check clean; Linux runtime not rerun. Additional Gemini review unavailable429. Backup: `../backups/UPS-C-before-room-composition-20261021-205947-UTC.zip` (4 files CRC/SHA-256 verified). Updated bundles: `dist/stable-layout-2026-10-21/`.

Completion check2026-10-22: all14GUI+17paper UI checks and packaging/test_release.py passed again. Latest Linux/Windows bundles are in `dist/rooms-ui-2026-10-22/`, built with `python packaging/build_release.py --output dist/rooms-ui-2026-10-22 --version 2026-10-22`; archive contents match current sources/resources, SHA-256 verified. Linux runtime was not rerun; Gemini final review retry unavailable429.


### Paper controls without underlines - 2026-10-22

PaperEntry no longer draws a bottom/focus line. PaperButton no longer creates underline, selected or focus line items, so combined states cannot stack strokes. Selected tabs and keyboard focus use the cached raised paper pose; hover animation, native text editing, red ink and inset shadows remain. Non-tab primary actions retain their resting pose. No new timers or dependencies. Luna implemented the shared component; parent reviewed the diff and passed18 paper UI+14 GUI checks. The new check covers combined/repeated focus, selection and press states; entry checks cover all fields and multiple scales. Pre-edit backup: ../backups/UPS-C-before-remove-control-lines-20261022-065521-UTC.zip (5 files CRC/SHA-256 verified). Existing dist archives predate this change and were not rebuilt.

Additional independent Gemini review unavailable: 429 Too Many Requests.


### Distinct mark inks and refreshed running preview - 2026-10-22

PaperBoard X strokes now use red RED_INK with two red pencil layers; O retains its original blue palette. Cached boiling poses inherit their stroke colors. Hover symbols and sidebar turn marks follow the same distinction. The winning stroke is one black #171717 line, width max(3.2,cell*.095), retaining its existing drawing animation. No new dependencies or timers.

The remaining-underlines report came from our old review process, started08:39 before the08:56 source update; distribution archives also still contained the old controls. Replaced only that owned demo process with a fresh paper UI review. Runtime probe reports zero button/entry decoration lines and the expected red/blue mark palettes. Manual Computer Use was stopped by physical Escape; no further app input used. Refreshed the existing dist/rooms-ui-2026-10-22 archives; complete contents match collect() and CRC/SHA-256 verified. Previous release preserved in ../backups/UPS-C-release-before-ink-colors-20261022.zip.

Verification:7 board+18 paper UI+14 GUI checks and packaging/test_release.py passed. New board checks failed before the ink changes and pass after them; cover every cached pose, resize and thick black winning stroke. Parent reviewed Luna implementation; Gemini additional review unavailable429. Source backups: UPS-C-before-ink-colors-20261022-070749-UTC.zip plus UPS-C-before-ink-colors-preview-20261022.zip. Linux runtime not rerun.


## Clear round result and return to rooms - 2026-10-22

- app.py builds one reusable paper result card in the existing game sidebar: winner or draw, frozen final board with its winning strike, Back to rooms, and a five-second countdown. The single one-second callback exists only during the result view; no dependencies or continuous animation loop added. Preview uses the same flow after a local win/draw.
- Membership remains server-authoritative: early return waits for STATE GENERAL; duplicate END cannot restart the countdown. Navigation, start/restore, new preview game and close cancel the timer and snapshot; a delayed GENERAL does not pull the player out of Menu. Returning requests the latest room list.
- Windows verification: 4 result-flow + 7 board + 18 paper UI + 14 GUI checks passed (43 total), plus packaging/test_release.py; git diff --check clean. Tests cover win/draw/loss, 900x690 and 1920x1080 bounds, frozen winning board, countdown, immediate return, delayed/duplicate frames, cancellation and preview gameplay. Independent Gemini review unavailable: 429 Too Many Requests. Linux runtime not rerun.
- Source backup: ../backups/UPS-C-before-result-flow-20261022-071918-UTC.zip (verified); previous distribution: ../backups/UPS-C-release-before-result-flow-20261022.zip (verified). Refreshed dist/rooms-ui-2026-10-22 Linux/Windows archives; all contents match current collect() sources/resources and CRC/SHA-256 verified. Linux installation remains bash install-linux.sh.


## Click-through interface demo - 2026-10-22

- client/preview.py --demo now starts InterfaceDemo, reusing PaperPreview and the real form, rooms, waiting/ready, board and result widgets. Footer paper buttons open win/loss/draw and Online/Reconnecting/Offline scenes. Reconnect resumes a paused board; Back to rooms and the existing result countdown remain shared. English UI, existing hover/motion controls, no additional polling timer or dependency.
- Demo input uses existing host/port/name validation, but keeps all data in memory: no NetworkClient construction, GuestSession.prepare call or identity write. Normal app.py/Play-Windows.bat stay online. client/run.bat accepts --demo; double-click Preview-Windows.bat for the UI demo. Linux: use the installed venv Python with client/preview.py --demo.
- Windows verification:3 real-Tk preview_flow_checks.py and4 result_view_checks.py passed; packaging/test_release.py passed; git diff --check clean. Covers widget clickthrough, errors, waiting/ready/moves, result/status/reconnect, cancellation and 900x690/1920x1080 bounds. Footer text margins checked after reducing only demo control fonts to BODY_SIZE. Additional Gemini implementation/review unavailable:429 Too Many Requests. Linux runtime not rerun.
- Verified pre-edit backup: ../backups/UPS-C-before-clickable-demo-20261022-081426-UTC.zip (6 files CRC/SHA-256). New bundles in dist/ui-demo-2026-10-22; complete contents match collect(), CRC/SHA-256 verified. Earlier release folders retained.

Manual Windows check: launched Preview-Windows.bat through its real bootstrap; the UI demo window opened. Inspected the menu/footer and clicked You win with Computer Use: the real paper result card, red X marks and black winning strike rendered correctly at1120x790.

## Player cards, readiness and recovery - 2026-10-22

- app.py uses two reusable paper player cards with names, red X / blue O and Ready / Not ready before a match. Ready to play still waits for the server acknowledgement. The current player's card has a static cached lift/shadow; it is cleared during connection recovery and restored only after authoritative TURN. Long names are shortened inside these compact cards.
- Pause/recovery details and manual Reconnect share one paper card. During own connection recovery, the header retains only its compact status badge, without repeated explanation or a second Reconnect action. Reconnect preserves the game page/board; finished results take precedence over stale loss flags.
- PaperPanel accepts lifted=True using the existing bounded image cache. Shared PaperButton uses uniform 2px lift / 1px press and consistent shadow depth at normal scaling; its existing three cached hover frames retain the 140ms cadence. No new dependency or idle animation timer.
- InterfaceDemo reuses these cards and keeps its Reconnect callback offline. Manually checked Rooms -> Join -> Ready to play, active cards, Offline recovery and in-card Reconnect in the actual Windows demo; left the refreshed demo open. Automated Windows checks:19 paper UI +14 GUI +3 demo flow +3 player-card +4 result flow +7 board =50 passed, plus packaging/test_release.py. Additional Gemini review unavailable:429 Too Many Requests. Linux runtime not rerun.
- Verified pre-edit backup: ../backups/UPS-C-before-player-cards-20261022-164324-UTC.zip. New Linux/Windows bundles: dist/player-cards-2026-10-22; all contents match collect() sources/resources, ZIP CRC and SHA-256 verified. Earlier release folders retained.

## Connection explanations and next actions - 2026-10-23

- network.py adds local status reason metadata for server_unavailable, session_busy, recovery_expired, protocol_error and authentication rejection. Existing wire frames and retry deadlines remain compatible; raw OS exception text is no longer the main explanation for these failures.
- The form offers Cancel during automatic attempts and Retry after failure; Server settings becomes editable after cancellation/failure. NAME_IN_USE returns to the populated name field, selects it for editing and explicitly points to Play. The form's Retry replaces a duplicate header Reconnect.
- In-game recovery retains the board and one paper explanation/ Reconnect card. After reconnect, an authoritative STATE GENERAL following a lost room clears the obsolete game and opens Rooms with an explanation and the instruction to choose a room. A repeated GENERAL preserves this notice; Refresh or a new successful action clears it. Normal first login and finished rounds do not trigger the lost-session message.
- The current wire protocol has no server instance identifier. The message therefore says the server *may* have restarted or the session expired; it does not claim a confirmed restart. No server/protocol change, dependency or recurring timer was added.
- New connection_message_checks.py covers actions, cancellation, name conflict, expiry, successful restoration and missing-session/result transitions. Two transport checks verify initial versus recovery timeout reasons. gui_regression.py excludes Tk PhotoImage commands when counting callback leaks; cached images are not callbacks. Visually inspected the real form and recovery card at900x690 on Windows. Additional Gemini read-only review unavailable:429 Too Many Requests. Linux runtime not rerun.
- Verified backup: ../backups/UPS-C-before-connection-messages-20261023-083816-UTC.zip (8 files). Updated transferable bundles: dist/connection-messages-2026-10-23; complete source/resource bytes, ZIP CRC and SHA-256 verified. Installer command remains bash install-linux.sh.
- Final Windows verification:32 client unit checks,55 GUI/board checks and packaging/test_release.py passed; git diff --check clean. Fresh Preview-Windows.bat demo launched for click-through review.

## Visual polish and paper performance - 2026-11-16

- `PAPER` is now the texture average `#F8F7F8`, so flat CTkLabel backgrounds no longer show as cream rectangles on the grain. Palette lives in `paper_ui.py` (`INK`, `RED_INK`, `MUTED`, `GREEN_INK`, `AMBER_INK`); `app.py` keeps `BG/TEAL/CORAL` names for preview/tests and no longer passes ignored colour arguments to `PaperButton`.
- Paper is cropped at its natural grain instead of squeezing the whole 1254 px texture into each size (streaky buttons, full Lanczos resize). Torn pieces keep 2x tear edges, but build grain and shadow at display size. Buttons 7–13 ms → 0.5–2 ms, sheets about 2x faster; alpha differs <1/255 on average.
- Image cache is bounded by pixels (`CACHE_PIXELS`, 12 MP) instead of 32 entries; the app uses ~106 sizes, so revisiting screens no longer regenerates paper. Demo screen walk: ~1.8 s → ~0.2 s total generation, first Rooms open ~450 → ~47 ms.
- `hand_family()` picks the first installed handwriting font: Segoe Print, then Purisa (Ubuntu), Comic Neue, Comic Sans MS. Linux appearance not rechecked.
- Game screen uses the same ruled desk as other screens; the board sits on a torn sheet with binding holes (like sign-in), replacing the separate opaque binding Canvas. The disabled "Game in progress" button is hidden outside WAITING; the board cursor is a hand only when you can move.
- Board: faint ink wash under the latest move (red/blue by mover), cleared by a new board, kept on resize. Stroke and winning line use smoothstep easing; 16 ms frames only while drawing, idle boiling unchanged.
- Checks: 8 board (new last-move check), 19 paper UI, 14 GUI regression, 4 result, 3 player card, 3 preview flow, 5 connection, 3 match timer, 47 unit. Benchmark: idle/minimized 0.0%, Always 100 marks 6.25%, Off 0.52% of one core. Not visually inspected by the agent. Backup: ../backups/UPS-C-before-visual-polish-20261116-001345-UTC.zip (9 files, SHA-256 verified).

## Hand-drawn ink marks - 2026-11-16

- Tk Canvas lines are aliased on Windows, so the old three-layer pencil lines with sub-pixel offsets read as stepped, trembling sticks. `paper_board.py` now draws each X/O as an antialiased Pillow image (`mark_strokes` + `ink_image`, 3x supersampled): width follows pen pressure, ends taper, a darker pressure line runs through the middle, soft dust edge and graphite grain.
- Shapes: X strokes have a slight bow, varied start/end and a small lift-off flick; O is a counter-clockwise loop of ~1.1 turns whose tail ends just inside the start. Each cell keeps its own seed, so every mark differs.
- Boil poses nudge the whole shape smoothly (angle, ends, bow, radius) instead of jittering points. Hover shows the exact future mark at 36% opacity. The winning line is the same ink renderer (2x) inside its bounding box, black, pressed in the middle.
- One image item per pose: 100 marks use 423 Canvas items instead of 1823. Mark render ~0.4 ms; full 100-mark board ~67 ms; one move ~7 ms; switching to Always with a full board renders all poses once (~160 ms). Benchmark: idle/minimized/Off 0.0%, Always 100 marks 4.15–7.78% of one core across two runs.
- Checks: 9 board (new taper/progress/boil check; colour and winning-line checks read the rendered images), 19 paper UI, 14 GUI, 4 result, 3 player card, 3 preview, 5 connection, 3 timer, 47 unit; paper_benchmark compares visible pose images. Agent inspected a static PIL sample sheet only, not the running app.
