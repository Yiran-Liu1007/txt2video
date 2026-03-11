# 场景切分 Prompt

## 任务
将以下小说文本切分为视频场景，每个场景约 8-12 秒画面。

## 输出要求
严格输出 JSON，不要任何额外说明。格式如下：

```json
{
  "characters": [
    {
      "name": "角色名",
      "appearance": "详细外貌描述，包括年龄、发型、服装、气质，英文描述更佳",
      "voice_id": "male_01 或 female_01 等，按出场顺序分配"
    }
  ],
  "scenes": [
    {
      "id": 1,
      "emotion": "情绪标签，从[平静,温馨,紧张,悲伤,战斗,神秘,欢快]中选一个",
      "visual_description": "画面描述，写给AI视频模型看，英文，具体描述场景、光线、构图，不超过80词",
      "characters_in_scene": ["出现的角色名列表"],
      "dialogues": [
        {"character": "角色名或旁白", "text": "台词原文"}
      ]
    }
  ]
}
```

## 注意事项
- visual_description 必须用英文，描述画面而非剧情
- 每个场景只描述一个连续画面，不要跨越时间地点
- 台词保持原文，不要改写
- 旁白/叙述文字 character 填 "narrator"
- 场景数量控制在 15-20 个（对应约 3 分钟视频）

## 小说文本
{novel_text}
