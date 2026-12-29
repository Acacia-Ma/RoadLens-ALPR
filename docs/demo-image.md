# RoadLens-ALPR · 城市快速路示例图

[打开原始图片](../material/imgs/avenue.png) · [查看识别工作台](../rendering/workbench.png) · [English workbench](../rendering/en/workbench.png)

The Expressway sample is a synthetic demonstration image created with ImageGen. The locations and numbers in it are fictional. RoadLens-ALPR generates the overlays, corner points, readings and scores using its local weights. This scene checks the end-to-end workflow and does not measure accuracy on real traffic. The live camera screenshot uses this same image as a simulated video stream.

项目内的 `material/imgs/avenue.png` 是为本次重构用内置 ImageGen 生成的演示素材，画幅 1672 × 941。两辆车的号牌来自生成提示，场景不对应真实通行记录。界面中的检测框、关键点、号码和得分由本地权重计算。可用它检查界面和推理链路，不能据此衡量真实场景准确率。

## 生成时使用的完整提示词

```text
One wide landscape 16:9 high resolution realistic photograph for a Chinese number plate detection software demo dataset. No UI, no reticles, no labels, no graphics. The camera points down slightly from an urban traffic camera at a modern tree-lined Shanghai avenue from above and BEHIND the cars. TWO main late model cars driving away side by side in separate lanes, both fully visible from the rear, with crisp, legible, realistic rectangular Chinese license plates. Frame the cars large. On the LEFT in foreground (center x 31%, y 60%), a sporty glossy dark teal-blue sedan with distinctive red rear lights, bearing a standard blue Chinese license plate with white text exactly "沪A·6K219". On the RIGHT, one car-length further ahead (center x 69%, y 42%), a clean pearl white futuristic electric crossover SUV with a red light bar and a Chinese new energy light green plate with black text exactly "沪A·D58271". Rear views, no visible brand names. Both plates face the camera, around 9% of photo width each, do NOT obscure or blur either. A couple of distant traffic silhouettes permitted only in background. Broad dark asphalt with bright white broken lane markings leading upwards, warm yellow line at far left edge, concrete barriers, lush green roadside trees, soft late afternoon sunlight glancing off the cars, urban bridges and skyline faintly visible at top in distance. Sense of movement with sharp focus on both cars. Elevated professional documentary photography, cool slate shadows, natural highlights, realistic reflections, restrained filmic color grading and high contrast, visually beautiful. No people, no timestamp, no legible text other than the two license plates. Crop landscape 16:9.
```

其余内置图片和视频沿用原项目的示例素材。
