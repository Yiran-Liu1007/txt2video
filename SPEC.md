# t2v 项目开发规范（供 Codex 参考）

## 项目目标
将 TXT 小说批量转换为 1080p AI 视频，流水线全自动，支持断点续跑。

## 开发语言
Python 3.11+，异步优先（asyncio + aiohttp）

## 模块职责（严格单一职责）

### src/parser/novel_parser.py
- 读取 input/*.txt
- 调用 LLM（prompts/scene_split.md 模板）解析为结构化 JSON
- 输出写入 cache/scenes/scenes.json
- 接口：`async def parse(novel_path: str) -> dict`

### src/characters/character_gen.py
- 读取 scenes.json 中的 characters 列表
- 检查 cache/characters/{name}.png 是否已存在，存在则跳过
- 调用文生图 API 生成角色参考图
- 接口：`async def generate_all(characters: list) -> dict[str, str]`（返回 name→图片路径）

### src/tts/tts_client.py
- 读取场景台词列表
- 调用 Azure TTS，按 voice_id 分配音色
- 输出 cache/audio/scene_{id}_{idx}.mp3 + 返回时长（秒）
- 接口：`async def synthesize(scene_id: int, dialogues: list) -> list[AudioSegment]`

### src/video/video_gen.py
- 接收优化后的 visual_prompt + 时长
- 调用 Atlas SeedDance 1.5 Pro API
- 检查 cache/video/scene_{id}.mp4 是否存在，存在则跳过
- 接口：`async def generate(scene_id: int, prompt: str, duration: float) -> str`（返回视频路径）

### src/bgm/bgm_matcher.py
- 接收情绪标签列表
- 查询 Freesound API 或本地音乐库
- 返回匹配的音频文件路径
- 接口：`def match(emotion: str, duration: float) -> str`

### src/composer/ffmpeg_composer.py
- 接收所有片段路径、音频路径、BGM 路径
- 用 ffmpeg-python 库合成最终视频
- 生成 SRT 字幕文件
- 接口：`def compose(scenes: list, output_path: str) -> str`

### main.py
- 串联所有模块，控制并发（asyncio.Semaphore）
- 读取 config/config.yaml
- 入口：`python main.py --input input/novel.txt --output output/final.mp4`

## 依赖库
```
anthropic
aiohttp
azure-cognitiveservices-speech
ffmpeg-python
pyyaml
tqdm
```

## 关键约束
1. **音频先行**：必须先完成 TTS 获取时长，再调用视频生成
2. **缓存检查**：每个生成步骤前检查缓存，已有文件直接跳过
3. **并发控制**：视频生成用 asyncio.Semaphore(config.video.max_concurrent) 限速
4. **错误处理**：单个片段失败不中断整体流程，记录失败列表，最后报告
5. **配置外置**：所有 API key 和参数从 config.yaml 读取，代码中无硬编码

## API 调用规范

### Atlas SeedDance 调用示意
```python
# POST {atlas_base_url}/v1/video/generate
{
  "model": "seeddance-1.5-pro",
  "prompt": "...",
  "duration": 10,
  "resolution": "1080p",
  "first_frame_image": "base64..."  # 可选，角色参考图
}
# 轮询任务状态直到完成，下载视频文件
```

### 情绪→BGM标签映射（bgm_matcher 内置）
```python
EMOTION_TAGS = {
    "紧张": ["tense", "suspense", "thriller"],
    "悲伤": ["sad", "melancholy", "emotional"],
    "温馨": ["warm", "gentle", "peaceful"],
    "战斗": ["action", "intense", "epic"],
    "神秘": ["mysterious", "dark ambient"],
    "欢快": ["happy", "upbeat", "cheerful"],
    "平静": ["ambient", "calm", "relaxing"],
}
```

## 输出文件结构
```
output/
├── final_1080p.mp4     # 最终视频
└── subtitles.srt       # 字幕文件（同步输出）
```
