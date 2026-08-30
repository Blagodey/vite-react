# video-essay

Заготовка пайплайну для збірки відео з бази нарізаних сцен: нарізка за
монтажним листом, нормалізація різнорідних кліпів, титри, закадровий голос
з музичною підкладкою і автоматичним дакінгом, експорт + .srt.

Потребує `ffmpeg`/`ffprobe` у PATH та Python 3.11+.

## Використання

    python3 scripts/scan.py clips/                      # інвентаризація бази
    python3 scripts/scan.py clips/ --stub project.json  # чернетка монтажного листа
    python3 scripts/build.py project.json -o out/essay.mp4

## Монтажний лист

```json
{
  "output": { "preset": "youtube" },
  "audio": { "voiceover": "assets/vo.wav", "music": "assets/music.mp3",
             "music_gain_db": -20, "duck_db": -11 },
  "segments": [
    { "id": "intro", "kind": "color", "duration": 2.0,
      "title": { "text": "Теза", "position": "center" } },
    { "id": "s01", "source": "clips/a.mp4", "start": 12.5, "end": 17.0,
      "speed": 1.0, "fade_in": 0.3, "fade_out": 0.3,
      "title": { "text": "Підпис", "start": 0.5, "duration": 2.5 },
      "narration": "Текст у .srt для цього сегмента." }
  ]
}
```

Пресети виводу: `youtube` (1920x1080), `youtube4k`, `vertical` (1080x1920),
`square`. Кліпи іншого розміру масштабуються зі збереженням пропорцій і
доповнюються полями.

## Стан

`scan.py` і посегментний рендер перевірені на тестових кліпах. Фінальний
мікс звуку (дакінг музики під голос) після останньої правки маршрутизації
фільтра ще не переганявся — перед бойовим використанням варто прогнати один
короткий проєкт.
