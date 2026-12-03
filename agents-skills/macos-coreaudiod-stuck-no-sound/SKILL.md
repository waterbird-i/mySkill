---
name: macos-coreaudiod-stuck-no-sound
description: Use when a Mac has no sound and `get volume settings` returns `missing value` for output volume.
tags: ["macos", "audio", "coreaudiod", "osascript", "自习"]
---

# 本机没声音：先证明是 coreaudiod 卡死，再重启并解静音

`osascript` 读到的音量是 `missing value`、`system_profiler` 里能看到扬声器却没有 `Default Output Device: Yes`，说明 `coreaudiod` 进程还活着但没把设备设为默认，此时调音量、切静音都无效。本流程给出判定命令、走 GUI 授权重启 `coreaudiod` 的方式，以及重启后必须补的解除静音动作。它**不**处理外接声卡/蓝牙耳机配对错误，也**不**改音频 MIDI 设置里的多输出设备；只解决内置扬声器“设备在、就是没声”。

## When to Use

- 触发语：「本机没声音」「声音一直打不开」「帮我打开声音」「音量条拖了没反应」「音量显示不出来」。
- 现场特征：机器是 macOS，`pgrep -l coreaudiod` 有 PID，`system_profiler SPAudioDataType` 列出 `MacBook Pro扬声器` 但缺默认设备行。
- Don't use for：蓝牙/外接设备的配对与切换（先用 `SwitchAudioSource -a` 查设备列表）、单个 App 无声（去查 App 的音频输出设置）、需要改采样率或多输出设备聚合的场景。

## Procedure

1. 一次拿齐三份证据：音量状态、设备列表、守护进程是否在跑：
   `osascript -e 'get volume settings'; echo ---; system_profiler SPAudioDataType 2>/dev/null | head -60; echo ---; pgrep -l coreaudiod`
   卡死的特征输出：`output volume:missing value, input volume:missing value, alert volume:100, output muted:missing value`，设备表里有 `MacBook Pro扬声器 / Output Channels: 2`，但**没有**任何 `Default Output Device: Yes`，且 `pgrep` 仍打印 `316 coreaudiod`。
2. 反向确认不是“设备没被识别”：`system_profiler SPAudioDataType | grep -i default` 输出为空即“设备在、默认没设”。若连设备都没列出来，别走本流程，先查硬件/`Audio MIDI 设置`。
3. `coreaudiod` 属于 root，非交互 shell 里 `sudo` 拿不到密码：
   `sudo -n killall coreaudiod` → `sudo: a password is required`（`exit=1`）。这条失败是预期的，不要据此判定“重启失败”。
4. 改用 osascript 的 GUI 授权弹窗重启（会弹系统密码框，必须让用户自己输入）：
   `osascript -e 'do shell script "killall coreaudiod" with administrator privileges' 2>&1; echo "exit=$?"; sleep 4; osascript -e 'get volume settings'; system_profiler SPAudioDataType | grep -i default`
   成功判据：`exit=0`，`sleep 4` 后 `system_profiler ... | grep -i default` 出现 `Default Input Device: Yes`、`Default Output Device: Yes`、`Default System Output Device: Yes`。
5. 重启后音量是 0 且静音（参考：`output volume:0, input volume:17, alert volume:100, output muted:true`）。重启**不会**自动恢复出声，必须显式解除静音并给一个非零音量：
   `osascript -e 'set volume output volume 50 without output muted'; osascript -e 'get volume settings'; afplay /System/Library/Sounds/Glass.aiff; echo played=$?`
6. 汇报时写清“原因 / 处理 / 验证”三段：原因是 `coreaudiod` 卡死而非音量被静音；处理是授权重启 + 解除静音设到 50；验证是 `output volume:50 ... output muted:false` 加上 `afplay` 退出码 0（用户应能听到 Glass 提示音）。并给出复发时的自救命令 `sudo killall coreaudiod`。

## Pitfalls

- **`missing value` 不是“音量为 0”。** 它表示系统没有默认输出设备可读；此时 `set volume output volume 50` 会静默失败或无效，必须先重启 `coreaudiod`。
- **`pgrep` 有 `coreaudiod` 不代表它工作正常。** 卡死状态下进程一直在，唯一可靠信号是 `get volume settings` 的 `missing value` 与 `Default Output Device` 缺失。
- **`sudo -n killall coreaudiod` 报 `a password is required` 是权限模型，不是修复失败。** 不要因此改用 `kill -9`（同样没权限），也不要让用户去终端手敲——`osascript ... with administrator privileges` 会弹 GUI 密码框，是这条链路上唯一可行方式。
- **重启音频服务本身就会把输出置为 0 且静音。** 只做第 4 步就收工会得到“重启完还是没声音”的假失败结论。
- **只看设备是否列出会误判。** `MacBook Pro扬声器` 在卡死时也是列出的；判据是 `Default Output Device: Yes` 这一行。
- **`killall coreaudiod` 会短暂中断所有正在播放的音频。** 有会议/录音在跑时先确认再执行。
- **别把外接设备问题套进本流程。** 蓝牙耳机连不上、AirPlay 不出声时 `Default Output Device` 通常是有值的，方向完全不同。

## Verification

`osascript -e 'get volume settings'` 返回数值型 `output volume:50` 且 `output muted:false`，同时 `system_profiler SPAudioDataType | grep -i default` 出现 `Default Output Device: Yes`，并且 `afplay /System/Library/Sounds/Glass.aiff` 的 `played=0`；三条同时成立才能说“声音已经打开”。
