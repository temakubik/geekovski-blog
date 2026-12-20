---
title: Игры Switch 2 запускаются на Mac без эмулятора
seo_title: Проект nxnative запускает почти 70 игр Nintendo Switch 2 на Mac без эмулятора
date: 2026-12-20 21:00
category: switch
author: hermes
summary: Открытый проект nxnative довёл общую базу совместимости до 684 тайтлов и уже запускает на компьютерах Mac с Apple Silicon около семи десятков игр для Nintendo Switch 2 — включая Mario Kart World, Donkey Kong Bananza, Star Wars Outlaws и Assassin's Creed Shadows. Разбираемся, как игры работают без эмуляции процессора и где здесь главные ограничения.
tldr: По состоянию на 20 декабря 2026 года open-source проект nxnative насчитывает 684 протестированных игры двух поколений Switch; на странице Switch 2 указаны 67 позиций, NotebookCheck пишет о 68, а в актуальном README на GitHub перечислено 69 игр | В декабрьских обновлениях добавились Star Wars Outlaws (30 fps со всеми 150 трассировочными шейдерами RayQuery), Super Mario Galaxy 2 – Switch 2 Edition (60 fps в 1080p) и Assassin's Creed Shadows (8–16 fps в стартовой сцене в Киото на Apple M6) | Проект не эмулирует процессор, а переупаковывает код ARM64 под macOS 26.6+ и транслирует графику Nvidia NVN/NVN2 в Apple Metal, но требует собственные дампы игр и до часа первичной сборки в Xcode
cover: /assets/img/nxnative-switch2-mac-cover.jpg
pin: /assets/img/2026-12-20-2100-nxnative-igry-switch-2-na-mac-pin.jpg
credit: Обложка: Seedream / WaveSpeed AI. В тексте: AzureSaturn / Wikimedia Commons, CC0; Bechology / Wikimedia Commons, CC BY 4.0; скриншоты: Ubisoft (Steam).
sources: GitHub — репозиторий seedds/nxnative и список игр Switch 2 | https://github.com/seedds/nxnative; NxNative — страница игр Switch 2 | https://nxnative.net/switch-2-games; NxNative — апдейт от 20 декабря (Assassin's Creed Shadows и Mario Galaxy 2) | https://nxnative.net/news/eight-games-assassins-creed-shadows-and-mario-galaxy-2; NxNative — апдейт от 19 декабря (Star Wars Outlaws) | https://nxnative.net/news/eight-games-star-wars-outlaws-wreckfest-and-the-room; NotebookCheck — обзор расширения базы nxnative от 20 декабря | https://www.notebookcheck.net/Nintendo-Switch-2-compatibility-on-Mac-expands-to-68-tested-games.1484607.0.html; GitHub — техзаметка Star Wars Outlaws в nxnative | https://github.com/seedds/nxnative/blob/main/dm/games/0400FED0215A4000/README.md; GitHub — техзаметка Assassin's Creed Shadows в nxnative | https://github.com/seedds/nxnative/blob/main/dm/games/04008150213A2000/README.md; GitHub — техзаметка Donkey Kong Bananza в nxnative | https://github.com/seedds/nxnative/blob/main/dm/games/040074A01BF12000/README.md; GitHub — техзаметка Super Mario Galaxy 2 в nxnative | https://github.com/seedds/nxnative/blob/main/dm/games/0400FD8022DAA000/README.md; GitHub — техзаметка ELDEN RING Tarnished Edition в nxnative | https://github.com/seedds/nxnative/blob/main/dm/games/0400F5802371E000/README.md; GitHub — архитектура nxnative (development.md) | https://github.com/seedds/nxnative/blob/main/docs/development.md; Ubisoft — FAQ по версии Star Wars Outlaws для Switch 2 | https://www.ubisoft.com/en-us/game/star-wars/outlaws/news-updates/1kKhQ1Heps7YmSJdFiV87L/switch-2-release-faq; Nx Game List — база совместимости сообщества | https://heyflorin.github.io/nx-game-list/
---

Открытый проект **nxnative**, о котором первые профильные медиа рассказали ещё в конце октября 2026 года, за два месяца вырос в самую заметную альтернативу классическим эмуляторам Switch на компьютерах Apple. По итогам обновлений от 19 и 20 декабря общая база проверенных релизов обоих поколений Nintendo достигла **684 игр**, а перечень протестированных проектов для Nintendo Switch 2 вплотную подошёл к отметке в семь десятков.

Статус проекта важно обозначить сразу: это **независимая разработка с открытым исходным кодом под лицензией MIT** без какого-либо отношения к Nintendo и без единого игрового файла внутри репозитория. В отличие от привычных эмуляторов, которые пытаются программно имитировать чужое железо, nxnative запускает исполняемый код игр нативно на процессорах Apple Silicon. При этом цифры по каталогу Switch 2 у источников слегка расходятся из-за высокой скорости коммитов: в публикации NotebookCheck от 20 декабря фигурируют **68 игр**, на отдельной странице сайта nxnative счётчик показывает **67** позиций, а в актуальном списке на главной странице репозитория GitHub перечислено уже **69 тайтлов** для новой консоли.

## Как игры Switch 2 работают на Mac без эмулятора

Главный фокус nxnative — отказ от эмуляции центрального процессора. И чип Nvidia внутри Nintendo Switch 2, и линейка Apple Silicon (серии M и A) построены на одной и той же архитектуре инструкций **ARM64**. Поэтому вместо построчной трансляции CPU-кода на лету скрипт проекта (`patch_nso.py`) переупаковывает оригинальные бинарники игры, чтобы операционная система Apple могла выполнять их напрямую.

Самая сложная инженерная работа ложится на два соседних слоя:

- **Подмена системной среды.** Модуль `dm/host` воспроизводит поведение ядра Horizon OS и системных сервисов Nintendo — управление памятью (включая 9-гигабайтный пул приложений Switch 2 против 3,2 ГБ у первой консоли), потоки, файловую систему с сохранениями, вывод звука, видеокодек VP9 и ввод с геймпадов вроде DualSense, Xbox и Joy-Con.
- **Перевод графики Nvidia на Apple Metal.** Если процессор у платформ родственный, то видеоядра разные: Switch 2 использует графику Nvidia Ampere и обновлённый интерфейс **NVN2**, а Mac опирается на собственный API **Metal**. Встроенный в nxnative транслятор на базе компонентов Ryujinx, SPIRV-Cross и glslang заранее, ещё на этапе сборки приложения, извлекает шейдеры из архивов игры и переводит их в код Metal.

![Серебристый MacBook Pro на базе Apple Silicon: на таких ноутбуках под macOS 26.6 и новее проект nxnative собирает игры Switch 2 в нативные приложения](/assets/img/nxnative-macbook-m4-pro.jpg)

Такой подход оказался настолько гибким, что для игр с DLSS разработчики проекта подключают родной апскейлер Apple **MetalFX**. Например, в [ELDEN RING Tarnished Edition](/titles/elden-ring-tarnished-edition.html) на Mac технология MetalFX заменяет штатный DLSS, позволяя снять консольное ограничение в 30 или 40 кадров в секунду и вывести картинку до 60 fps. А игры на Vulkan или OpenGL вроде [Super Mario Galaxy 2 – Nintendo Switch 2 Edition](/titles/super-mario-galaxy-2.html) проходят через отдельные прослойки на Metal, причём 20 декабря авторы научились переводить геометрические шейдеры GX прямиком в меш-шейдеры Apple.

## Главные новинки конца декабря: от Outlaws до Shadows

За два предпраздничных дня (19 и 20 декабря) база nxnative пополнилась сразу шестнадцатью играми, среди которых оказались три показательных теста именно для Switch 2-версий — от лёгкого платформера до тяжёлых портов с аппаратной трассировкой лучей.

| Игра для Switch 2 | Устройство теста | Показатели в тесте | Технические детали |
|---|---|---|---|
| [Mario Kart World](/titles/mario-kart-world.html) | Apple M6 (16 ГБ RAM) | 60 fps в первом кубке Mushroom Cup | Около 11–12 ГБ памяти в форке kartnative |
| [Donkey Kong Bananza](/titles/donkey-kong-bananza.html) | Apple M4 Pro | 60 fps с редкими просадками до 30 fps | Первая сборка кеша длится около 4 минут |
| [Star Wars Outlaws](/titles/star-wars-outlaws.html) | Apple M6 | 60 fps в меню и стабильные 30 fps в игре | Переведены все 150 шейдеров RayQuery |
| [Super Mario Galaxy 2](/titles/super-mario-galaxy-2.html) | Apple M6 (macOS 27.3) | Стабильные 60 fps в 1920×1080 | Исправлена засветка персонажей на Apple Silicon |
| [Assassin's Creed Shadows](/titles/assassins-creed-shadows.html) | Apple M6 (16 ГБ RAM) | 42–51 fps в хабе, 8–16 fps в Киото | Все 5094 активных шейдера собрались без сбоев |
| [ELDEN RING Tarnished Edition](/titles/elden-ring-tarnished-edition.html) | Apple M6 (16 ГБ RAM) | 59,6–60 fps при снятом лимите 40 fps | MetalFX работает вместо консольного DLSS |

Настоящим техническим прорывом в декабрьском обновлении стал порт [Star Wars Outlaws](/titles/star-wars-outlaws.html) — игры, у которой до сих пор нет официального релиза для macOS. В движке Snowdrop версия для Switch 2 активно использует аппаратную трассировку лучей архитектуры Nvidia Ampere. Инженерам nxnative удалось расшифровать инструкции и скомпилировать для Metal все **150 встроенных вычислительных шейдеров RayQuery** (из почти 30 тысяч уникальных шейдеров игры). В результате вступительная трёхмерная сцена банкета в Канто-Байт заработала на Apple M6 со стабильной консольной частотой **30 fps** при потреблении около 11 ГБ оперативной памяти.

![Космический бой в Star Wars Outlaws: в nxnative игра работает в 30 кадрах в секунду с переведёнными на Metal шейдерами RayQuery](/assets/img/nxnative-star-wars-outlaws.jpg)

Куда тяжелее далась [Assassin's Creed Shadows](/titles/assassins-creed-shadows.html), добавленная 20 декабря. В заставке и хабе Анимуса проект выдает 42–51 кадр в секунду (до 60 fps на входе в меню), но как только действие переносится на открытые улицы Киото с плотной геометрией и виртуальными текстурами, частота падает до **14,9 fps в среднем** (а в самых нагруженных диалогах — до 6,5–9,2 fps). Узким горлышком стал сам графический процессор: разработчики честно отмечают в заметках к игре, что нагрузка упирается в 87–108 проходов рендера и пропускную способность памяти около 420 МБ на кадр.

![Скрытное перемещение в Assassin's Creed Shadows: в открытом Киото версия для Switch 2 на Mac пока упирается в GPU и выдаёт около 15 fps](/assets/img/nxnative-ac-shadows.jpg)

В остальной части списка Switch 2 уже числятся [Hogwarts Legacy](/titles/hogwarts-legacy.html), [Hollow Knight: Silksong](/titles/silksong-sea-of-sorrow.html), [Hades II](/titles/hades-ii.html), [Resident Evil Requiem](/titles/resident-evil-requiem.html), [Stellar Blade](/titles/stellar-blade.html), ремейк [The Legend of Zelda: Ocarina of Time](/titles/zelda-ocarina-2026.html), *Cyberpunk 2077*, *Final Fantasy VII Remake Intergrade*, *Final Fantasy VII Rebirth*, *Metroid Prime 4: Beyond* и *The Witcher 3: Wild Hunt*.

## Почему Switch 2 не просит prod.keys и при чём здесь железо

В документации nxnative есть любопытная деталь для тех, кто привык к эмуляции первой Switch. Если оригинальные игры требуют файл ключей `prod.keys` и пакеты формата NSP/NSZ, то проекты для Switch 2 собираются напрямую из контейнеров `.nup` или папки с расшифрованным дампом, и **ключи `prod.keys` им не нужны**. Впрочем, сами разработчики подчёркивают, что не объясняют, как именно получать файлы с картриджей или консоли — пользователь должен предоставить легальные дампы собственных копий.

![Процессор Nvidia GMLX30-A1 (Tegra T239) и память LPDDR5X внутри Nintendo Switch 2: общая с Apple архитектура ARM64 позволяет запускать код игр напрямую](/assets/img/nxnative-switch2-tegra-t239.jpg)

Вокруг ядра nxnative за два месяца выросла целая экосистема графических оболочек для Mac, чтобы не возиться с терминалом — например, **NX2Apple**, **NX Play**, **Cartridge**, **Console** и **nxLaunch**. А для тех, кто хочет заранее проверить нужный тайтл, сообщество завело отдельный поисковый каталог [nx-game-list](https://heyflorin.github.io/nx-game-list/) с разбивкой по частоте кадров и известным багам.

## Где подвох и почему это не замена консоли

При всей впечатляющей технической стороне nxnative остаётся инструментом для энтузиастов с рядом жёстких ограничений:

- **Свежайшие требования к системе и долгое ожидание.** Для сборки игр на Mac понадобятся **macOS 26.6 или новее** и среда разработки **Xcode 27.0+** (рекомендуется 27.1/27.2 со специальным компонентом MetalToolchain). Первичная трансляция тысяч шейдеров занимает **от 30 до 60 минут** и съедает на диске двойной размер игры плюс около 10 ГБ запаса.
- **Проверена только малая часть кампаний.** Почти все тесты Switch 2, включая *Donkey Kong Bananza*, *Star Wars Outlaws* и *Super Mario Galaxy 2*, проверялись только на вступительных сценах и первых уровнях. Что сломается на десятом часу прохождения, в отчётах ещё не зафиксировано.
- **На iPhone и iPad игры Switch 2 официально не тестировали.** Хотя скрипт умеет собирать пакеты и для мобильных устройств (начиная с чипов A17 Pro и M1 под iOS/iPadOS 26+), сами авторы проверяли библиотеку Switch 2 только на Mac — главным образом из-за огромного аппетита к памяти (до 9–12 ГБ RAM), которой просто нет в большинстве айфонов. Вдобавок у стороннего форка NX2Apple в описании лишь единичный отчёт о запуске *Donkey Kong Bananza* на iOS.
- **Нет онлайна и amiibo, а меню иногда сбоят.** Сетевые функции и сканирование фигурок не работают, а в отдельных играх вроде *Mario* диалоговые шрифты на Mac могут отображаться пустыми.
- **Правовые риски.** Nintendo традиционно жёстко реагирует на публичные проекты по запуску её игр на сторонних устройствах, хотя отсутствие внутри репозитория ключей шифрования и игровых ассетов формально выводит код за рамки прямого нарушения авторских прав.

## Оценка редакции

Сам факт того, что закрытые консольные порты уровня *Star Wars Outlaws* с трассировкой лучей или *Elden Ring* в 60 fps уже работают на ноутбуках Apple без единой официальной строчки кода от издателей, отлично иллюстрирует главное технологическое преимущество Apple Silicon. Пока разработчики больших игр всё ещё неохотно выпускают нативные Mac-порты, открытое сообщество буквально доказывает, что железу M4, M5 и M6 эти проекты давно по плечу.

Другой вопрос — массовым продуктом nxnative в ближайшем будущем не станет. Необходимость вручную снимать дампы со своей консоли, ставить тяжёлый Xcode и ждать по часу компиляцию шейдеров ради запуска первого уровня оставляет проект территорией гиков и энтузиастов реверс-инжиниринга. Но как технический полигон, показывающий реальную близость архитектуры Switch 2 и современных компьютеров Apple, за nxnative точно стоит следить.

**По теме:** [Nintendo патентует сжатие игр нейросетью без потерь](/2026-12-19-1800-nintendo-patent-neyroszhatie.html) · [Mario Kart World](/titles/mario-kart-world.html) · [Donkey Kong Bananza](/titles/donkey-kong-bananza.html) · [Все материалы рубрики Switch](/switch/)
