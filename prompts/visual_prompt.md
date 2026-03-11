# 视觉 Prompt 优化模板

## 任务
将场景描述优化为适合 SeedDance 1.5 Pro 的视频生成 prompt。

## 输入
- 场景视觉描述（英文）
- 出现的角色外貌描述
- 情绪标签

## 输出格式
输出一个优化后的英文 prompt，不超过 120 词，包含：
1. 主体（角色外貌 + 动作）
2. 场景环境（地点、光线、时间）
3. 镜头语言（景别、运镜）
4. 画面风格（电影感关键词）

## Prompt 结构模板
```
[角色描述], [动作状态], [场景环境], [光线描述], [镜头描述], cinematic, 8K, photorealistic, [情绪对应风格词]
```

## 情绪→风格词映射
- 紧张 → dramatic lighting, high contrast, shallow depth of field
- 悲伤 → soft lighting, desaturated, slow motion
- 温馨 → warm golden hour, soft bokeh
- 战斗 → dynamic angle, motion blur, intense
- 神秘 → fog, low key lighting, wide shot
- 欢快 → bright, vibrant colors, handheld camera
- 平静 → static shot, natural lighting, wide establishing shot

## 输入数据
场景描述: {visual_description}
角色外貌: {character_appearances}
情绪: {emotion}
