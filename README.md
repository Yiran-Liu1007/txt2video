# t2v — 小说转AI视频批量生成系统

## 项目概述

将 TXT 格式小说自动转换为 1080p AI 视频（目标时长 3 分钟），包含多角色配音、BGM 和字幕。

## 技术栈

| 模块 | 技术选型 | 说明 |
|------|---------|------|
| LLM 解析 | Claude Haiku（可替换） | 场景切分、台词提取、情绪标注 |
| 角色参考图 | 文生图 API（Flux/SDXL via Atlas） | 每角色生成一次，缓存复用 |
| 视频生成 | SeedDance 1.5 Pro via Atlas | 核心成本模块 |
| TTS | 微软 Azure TTS（免费额度）/ 可替换 | 多角色音色 |
| BGM | Freesound API（免费） | 按情绪标签匹配本地/远程音乐 |
| 合成 | FFmpeg | 视频拼接 + 混音 + 字幕 |

## 目录结构

```
t2v/
├── input/                  # 输入小说 TXT 文件
├── output/                 # 最终输出视频
├── cache/
│   ├── characters/         # 角色参考图（PNG）
│   ├── scenes/             # 场景分镜 JSON
│   ├── audio/              # TTS 生成的台词音频
│   └── video/              # SeedDance 生成的视频片段
├── src/
│   ├── parser/             # 小说解析模块
│   ├── characters/         # 角色参考图生成模块
│   ├── tts/                # 文字转语音模块
│   ├── video/              # 视频片段生成模块
│   ├── bgm/                # BGM 匹配模块
│   └── composer/           # FFmpeg 合成模块
├── config/
│   └── config.yaml         # API keys、参数配置
├── prompts/                # 所有 LLM prompt 模板
│   ├── scene_split.md
│   ├── character_extract.md
│   └── visual_prompt.md
├── requirements.txt
├── main.py                 # 主入口，串联全流水线
└── README.md
```

## 完整流水线

```
输入: novel.txt
  │
  ▼
[1. parser] LLM 解析小说
  → 输出: scenes.json（场景列表）
  → 输出: characters.json（角色列表 + 外貌描述）
  │
  ▼
[2. characters] 角色参考图生成（仅首次，后续缓存）
  → 每个角色 → 文生图 API → cache/characters/{name}.png
  │
  ▼
[3. 逐场景并发处理]
  ├─ [tts] 台词文本 → 音频文件（获取精确时长）
  ├─ [video] 视觉 prompt + 参考图描述 + 时长 → SeedDance → 视频片段
  └─ [bgm] 情绪标签 → Freesound 匹配 → BGM 片段
  │
  ▼
[4. composer] FFmpeg 合成
  → 拼接视频片段
  → 叠加台词音频（主轨）
  → 叠加 BGM（副轨，-15dB）
  → 烧录 SRT 字幕
  │
输出: output/final_1080p.mp4
```

## 关键设计原则

1. **音频先行**：先生成 TTS 音频获取精确时长，再以该时长驱动视频生成，避免对齐问题
2. **角色一致性**：首次运行生成参考图并缓存，所有场景 prompt 附带角色外貌文字描述 + 参考图路径
3. **断点续跑**：每个阶段结果写入 cache，已完成的片段跳过重新生成，节省 API 费用
4. **并发控制**：视频生成并发数可配置（Atlas 限速），默认 3 并发
5. **配置外置**：所有 API key、模型参数、并发数均在 config.yaml，代码不硬编码

## 场景 JSON 格式（parser 输出）

```json
{
  "scenes": [
    {
      "id": 1,
      "duration_hint": 10,
      "characters": ["李明", "王芳"],
      "emotion": "紧张",
      "visual_description": "夜晚的街道，路灯昏黄，两人对峙",
      "dialogues": [
        {"character": "李明", "text": "你为什么要这样做？", "voice_id": "male_01"},
        {"character": "王芳", "text": "我没有选择。", "voice_id": "female_01"}
      ],
      "narration": "风吹过空旷的街道。"
    }
  ],
  "characters": [
    {
      "name": "李明",
      "appearance": "25岁男性，短发，穿黑色夹克，眼神坚定",
      "voice_id": "male_01"
    }
  ]
}
```

## 配置文件格式（config.yaml）

```yaml
apis:
  atlas_base_url: "https://api.atlas.xxx"
  atlas_api_key: ""
  llm_model: "claude-haiku-3-5"
  tts_provider: "azure"  # azure | volcengine
  azure_tts_key: ""
  freesound_api_key: ""

video:
  resolution: "1080p"
  model: "seeddance-1.5-pro"
  max_concurrent: 3
  segment_max_duration: 12  # 秒

output:
  fps: 30
  bgm_volume: -15  # dB，相对台词
  subtitle: true
```
