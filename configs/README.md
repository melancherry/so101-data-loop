# 配置说明

本目录用于放硬件和相机配置。

## 相机软链接

在仓库根目录创建两个软链接，指向实际的 by-path 设备：

```bash
ln -s /dev/v4l/by-path/<front-camera-device> camera-front
ln -s /dev/v4l/by-path/<wrist-camera-device> camera-wrist
```

`camera-front` 和 `camera-wrist` 已被 `.gitignore` 忽略，不应提交。

## 标定

`calibration/` 保存一对特定 SO-101 的 LeRobot 标定示例。标定与具体机器绑定；舵机重新装配或更换齿轮后，需要重新标定。JSON 文件仅作参考，不是通用标定。
