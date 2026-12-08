# Diff Runner 使用说明（Agent 版）

本文档给未来的 AI 助手使用。目标：不阅读 `diff_runner.py` 源码，也能正确调用对拍器；
并能根据聊天框中提供的题目要求，写出符合该题目输入格式和约束的数据生成器。

> **v2 更新**：优先使用第九节「工作区配置」。旧章节中的 `diff_runner/generators/`、`test_data/`、`evaluation_records/` 路径是旧版默认；新版推荐用工作区配置的 `generators_dir`、`data_dir`、`records_dir` 定位。

## 一、目录约定

以下示例默认在项目根目录执行；使用工作区配置时，以配置中的 `data_dir` / `records_dir` / `discussion_dir` 为准。

对拍器：

```text
diff_runner\diff_runner.py
```

评测记录输出目录（无工作区配置时）：

```text
evaluation_records\
```

题目讨论、Debug、优化记录目录（无工作区配置时）：

```text
discussion_records\
```

题目专用的数据生成器目录：

```text
<generators_dir>\
```

当前已有示例：

```text
diff_runner\sample_generator.py
diff_runner\sample_config.json
<generators_dir>\<题号>_generator.py
```

## 二、对拍器原则与参数总表

- 对拍器本身不写死任何题目、用户代码或题解代码。
- 推荐使用工作区配置：只给 `--name` 即可自动定位题面、用户代码、题解和数据来源。
- 也可以显式提供参数：
  - `--name`：题目名
  - `--problem-md`：题目 Markdown 路径
  - `--user`：用户代码路径
  - `--correct`：题解代码路径
  - 测试数据来源：`--cases` / `--in-dir` / `--generator` / `--generator-exe` 之一
  - `--out-dir`：评测记录输出目录；有工作区配置时默认 `<records_dir>\<题目名>\`，否则为 `evaluation_records\<题目名>\`
- 对拍器会自动：
  1. 编译题解和用户代码；
  2. 逐组运行；
  3. 比较标准输出；
  4. 生成 Markdown 评测记录。

### 2.1 CLI 参数总表

| 参数 | 含义 | 默认值 |
|---|---|---|
| `--config` | 旧的 JSON 配置文件 | 无 |
| `--workspace-config` | 工作区配置文件 `aioj.workspace.json` | 当前目录存在时自动读取 |
| `--name` | 题目名 | 题目 Markdown 文件名 |
| `--problem-md` | 题目 Markdown 文件（工作区模式下可省略） | 无 |
| `--user` | 用户代码 `.cpp` | 无 |
| `--correct` | 题解代码 `.cpp` | 无 |
| `--cases` | 测试用例 JSON 文件 | 无 |
| `--in-dir` | 包含 `.in` 文件的目录 | 无 |
| `--generator` | 旧 Python 数据生成器 | 无 |
| `--generator-exe` | 外部数据生成入口；可为 `router.py` 或原生 exe | 无 |
| `--generator-params` | 传给 router 的 `<题号>.generator.json` 路径 | 无 |
| `--generator-timeout` | 外部生成入口的超时秒数 | `600` |
| `--no-cases-json` | 不写 `cases.json`（`--in-dir` / `--generator` 也生效） | 否 |
| `--dataset` | 数据集名，用于区分同一道题的多套数据 | 无 |
| `--cases-out` | 显式指定 `cases.json` 输出路径，优先级高于 `--dataset` | 无 |
| `--out-dir` | 评测记录输出目录 | `<records_dir>\<题目名>\`；无工作区时为 `evaluation_records\<题目名>\` |
| `--timeout` | 单个测试用例的用户程序超时秒数 | `1` |
| `--tle-policy` | TLE 熔断策略：`stop`（默认）或 `continue` | `stop` |
| `--compiler` | C++ 编译器 | `g++` |
| `--std` | C++ 标准 | `c++17` |
| `--seed` | 数据生成器随机种子 | 无 |
| `--submission` | 提交次数/记录编号 | 自动递增 |
| `--build-dir` | 编译临时目录 | 系统临时目录 |
| `--keep-build` | 保留编译和运行中间文件 | 否 |

### 2.2 显式数据来源与自动发现

显式数据来源 `--cases` / `--in-dir` / `--generator` / `--generator-exe` 一次只能指定一个。

- 有 `IN` 文件夹：优先使用 `IN/*.in`（也可显式 `--in-dir`）
- 有 `<题号>.generator.json` 与 `<题号>.cutter.py`：使用 router（见 2.3）
- 需要动态生成数据：使用 `--generator` 或 `--generator-exe`
- 不指定时按 2.4 的优先级自动发现。

> 旧的 `--in-dir` / `--generator` 行为保持兼容。

### 2.3 路由生成方式：--generator-exe

题目目录下有 `<题号>.generator.json` 与 `<题号>.cutter.py` 时，用工具侧的 router 生成 `.in`。

```powershell
python diff_runner\diff_runner.py `
  --workspace-config aioj.workspace.json `
  --name <题号> `
  --generator-exe <工具目录>\generator\router.py `
  --generator-params <题目目录>\<题号>.generator.json
```

要点：

- 入口是 `.py` 时对拍器用 `sys.executable` 调用；入口是原生 `.exe` 时直接执行；
- 对拍器会自动追加 `--seed` / `--output-dir`；提供 `--generator-params` 时追加 `--params`，router 模式会追加 `--manifest`。`cwd` 设为入口所在目录；
- `--seed` 不传时由对拍器生成 `run_seed`，并写入评测记录；
- 入口是 `router.py` 时：**只加载本次 manifest `files[].in` 列出的用例**（`status` 必须是 `ok`，`run_seed` 必须与本次一致），目录里的旧 `.in` 不参与评测；manifest 缺失 / 非 `ok` / `run_seed` 不匹配 / 列出的 `.in` 不存在或哈希不符 → 整轮失败，不静默回退到目录扫描；
- 入口是其它外部生成器（如 `xxx_router.py`、原生 `exe`）时：仍按目录扫描 `<data_dir>\<题号>\*.in`，并打印 `[警告]` 提示可能混入旧文件；
- 该模式**不写** `cases.json`。

### 2.4 数据来源优先级（软绑死）

只在**没有显式指定**数据来源时生效，优先级从高到低：

```text
显式 CLI（--cases / --in-dir / --generator / --generator-exe）
  > <题目目录>\IN\*.in
  > 工具目录\generator\router.py + <题目目录>\<题号>.generator.json
  > <题目目录>\<题号>_generator.exe
  > <generators_dir>\<题号>_generator.py
  > <题目目录>\<题号>_generator.py
```

规则：

- **显式 CLI 覆盖 IN**；默认行为仍是「有 IN 优先」；
- 默认 router 只有在 `router.py` 与 `<题号>.generator.json` **同时存在**时才启用，否则继续往下找；
- router 一旦启用但执行报错 -> **直接停止，不静默回退**；
- 显式指定失败即停；自动发现的目标不存在就跳过；
- 选中的数据源会打印 `[data-source] ...`。

## 三、用户自有输入方式：--in-dir

只需要 `.in` 文件，不需要 `.out`。对拍器已经内置 `.in` 读取和转换逻辑。

命令：

```powershell
python diff_runner\diff_runner.py `
  --name <题目名> `
  --problem-md <题目.md> `
  --user <用户代码.cpp> `
  --correct <题解代码.cpp> `
  --in-dir <包含 .in 文件的文件夹> `
  --timeout 1
```

对拍器会：

1. 读取 `--in-dir` 目录下所有 `.in` 文件；
2. 转换成对拍器内部使用的中间数据；
3. 自动保存到 `<data_dir>\<题目名>\cases.json`（无工作区配置时为 `test_data\<题目名>\cases.json`；`--no-cases-json` 可关闭）；
4. 使用这些用例运行对拍。

注意：

- 用户只需要提供 `.in` 文件；
- 不需要了解对拍器的内部数据格式；
- 不需要提供 `.out` 文件；
- `.in` 文件内容必须是题目要求的完整标准输入。

## 四、数据生成器方式：--generator

适合随机对拍、构造数据、T > 1 数据、边界数据等。

### 4.1 生成器接口

生成器是一个独立的 Python 文件，必须定义：

```python
def generate_cases(seed=None):
    return [
        {"name": "用例名1", "input": "完整标准输入字符串1"},
        {"name": "用例名2", "input": "完整标准输入字符串2"},
    ]
```

要求：

- 返回 `list[dict]` 或 `list[str]`。
- 每个用例的 `input` 必须是**一次完整运行的标准输入**，包含：
  - `T`
  - 接下来每组数据的完整内容
- 生成的数据必须严格符合题目约束。
- 不要向标准输出打印调试信息；只返回用例列表。
- 使用 `seed` 保证随机数据可复现。

对拍器会自动调用：

```python
cases = generate_cases(seed=seed)
```

如果没有传 `--seed`，则 `seed=None`。

对拍器会把生成器返回的用例自动保存到：

```text
<data_dir>\<题目名>\cases.json
```

无工作区配置时为 `test_data\<题目名>\cases.json`。

### 4.2 调用模板

```powershell
python diff_runner\diff_runner.py `
  --name <题目名> `
  --problem-md <题目.md> `
  --user <用户代码.cpp> `
  --correct <题解代码.cpp> `
  --generator <generators_dir>\<题目名>_generator.py `
  --seed 123 `
  --timeout 1
```

例如 UVA10364：

```powershell
python diff_runner\diff_runner.py `
  --name UVA10364 `
  --problem-md UVA10364\UVA10364.md `
  --user UVA10364\UVA10364.cpp `
  --correct UVA10364\UVA10364_correct.cpp `
  --generator <generators_dir>\UVA10364_generator.py `
  --seed 123 `
  --timeout 1
```

## 五、任意题目的标准流程

每次在聊天框中拿到一道新题后，按以下步骤操作。

### 5.1 提取题目信息

阅读题目 Markdown，提取：

- 输入格式；
- 输出格式；
- `T` 是否存在，范围是多少；
- 每组的参数范围；
- 数值范围；
- 特殊边界条件；
- 是否需要多测。

### 5.2 选择数据来源

优先检查题目目录下是否有 `IN` 文件夹。

- 如果存在 `IN` 文件夹，并且里面有 `.in` 文件：
  - 优先使用 `IN/*.in`；
  - 不需要再写生成器；
  - 旧流程会自动保存 `<data_dir>\<题目名>\cases.json`。
- 如果 `IN` 不存在或里面没有 `.in` 文件：
  - 优先检查 `<题号>.generator.json` + `<题号>.cutter.py`，使用 router；
  - 否则检查题目目录 `<题号>_generator.exe`；
  - 最后才在 `<generators_dir>\` 或题目目录下新建 `<题目名>_generator.py`，实现 `generate_cases(seed=None)`；
  - 旧流程会自动保存 `<data_dir>\<题目名>\cases.json`。

### 5.3 生成器建议包含的数据

- 最小规模边界数据；
- 最大规模边界数据；
- 随机小数据；
- 随机大规模数据；
- 构造 `yes` 数据；
- 构造 `no` 数据；
- 多测 `T > 1` 数据，如果题目支持。

### 5.4 独立检查生成器

```powershell
python "<generators_dir>\<题目名>_generator.py"
```

### 5.5 运行对拍器

使用 `.in` 文件夹：

```powershell
python diff_runner\diff_runner.py --name <题目名> --problem-md <题目.md> --user <用户代码.cpp> --correct <题解代码.cpp> --in-dir <题目文件夹>\IN --timeout 1
```

使用生成器：

```powershell
python diff_runner\diff_runner.py --name <题目名> --problem-md <题目.md> --user <用户代码.cpp> --correct <题解代码.cpp> --generator <generators_dir>\<题目名>_generator.py --seed 123 --timeout 1
```

### 5.6 router 模式的标准流程

```text
1. 读 <题号>.md，起草 <题号>.generator.json + <题号>.cutter.py
2. 把题面样例写进 samples[]（job / text / input / confirmed），与用户核对
3. 确认后用 --generator-exe + --generator-params 跑对拍器（或直接依赖自动发现）
4. 看 CLI 的 [data-source] 确认选中的是 router
5. 读评测记录里的 run_seed / manifest 路径复现问题
```

没有 `IN`、也没有 `<题号>.generator.json` 时，才会退回 4.x 的旧生成器方式。

## 六、通用生成器模板

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import random


def _format_tests(tests):
    """tests 是多个用例的参数列表，按题目输入格式拼接。"""
    lines = [str(len(tests))]
    for item in tests:
        lines.append(" ".join(map(str, item)))   # 按题目真实格式修改这里
    return "\n".join(lines) + "\n"


def generate_cases(seed=None):
    rng = random.Random(seed)
    cases = []

    # 1. 固定边界样例
    cases.append({
        "name": "固定样例1",
        "input": "1\n4 1 1 1 1\n",
    })

    # 2. 随机小数据
    for i in range(1, 11):
        n = rng.randint(4, 10)          # 按题目范围修改
        a = [rng.randint(1, 10000) for _ in range(n)]
        cases.append({
            "name": f"随机小-{i:02d}",
            "input": "1\n" + str(n) + " " + " ".join(map(str, a)) + "\n",
        })

    # 3. 随机较大数据
    for i in range(1, 6):
        n = rng.randint(11, 20)         # 按题目范围修改
        a = [rng.randint(1, 10000) for _ in range(n)]
        cases.append({
            "name": f"随机大-{i:02d}",
            "input": "1\n" + str(n) + " " + " ".join(map(str, a)) + "\n",
        })

    # 4. 多测 T > 1
    t = 3
    lines = [str(t)]
    for _ in range(t):
        n = rng.randint(4, 10)
        a = [rng.randint(1, 10000) for _ in range(n)]
        lines.append(str(n) + " " + " ".join(map(str, a)))
    cases.append({
        "name": "多测-T3",
        "input": "\n".join(lines) + "\n",
    })

    return cases
```

注意：模板必须根据题目实际输入格式修改，不能直接套用。

## 七、配置文件方式

也可以把参数写入 JSON 配置文件，避免每次写长命令。

示例：

```json
{
  "name": "UVA10364",
  "problem_md": "../UVA10364/UVA10364.md",
  "user": "../UVA10364/UVA10364.cpp",
  "correct": "../UVA10364/UVA10364_correct.cpp",
  "generator": "sample_generator.py",
  "out_dir": "../evaluation_records/UVA10364",
  "timeout": 1,
  "compiler": "g++",
  "std": "c++17"
}
```

调用：

```powershell
python diff_runner\diff_runner.py --config diff_runner\sample_config.json
```

相对路径按配置文件所在目录解析。

配置文件支持以下键：

| 配置键 | 对应 CLI 参数 | 说明 |
|---|---|---|
| `name` | `--name` | 题目名 |
| `problem_md` | `--problem-md` | 题目 Markdown |
| `user` | `--user` | 用户代码 |
| `correct` | `--correct` | 题解代码 |
| `cases` | `--cases` | 测试用例 JSON |
| `in_dir` | `--in-dir` | `.in` 文件夹 |
| `generator` | `--generator` | 旧 Python 数据生成器 |
| `generator_exe` | `--generator-exe` | 外部数据生成入口 |
| `generator_params` | `--generator-params` | router 的 spec 路径 |
| `dataset` | `--dataset` | 数据集名 |
| `cases_out` | `--cases-out` | `cases.json` 输出路径 |
| `out_dir` | `--out-dir` | 评测记录输出目录 |
| `timeout` | `--timeout` | 超时秒数 |
| `compiler` | `--compiler` | C++ 编译器 |
| `std` | `--std` | C++ 标准 |
| `seed` | `--seed` | 随机种子 |
| `submission` | `--submission` | 提交次数/记录编号 |
| `build_dir` | `--build-dir` | 编译临时目录 |

注意：

- `cases` / `in_dir` / `generator` / `generator_exe` 在配置中最多填一个。
- `--tle-policy`、`--no-cases-json` 当前只从命令行读取。
- 命令行参数优先于配置文件。

## 八、评测记录与目录写入行为

每次运行自动生成评测记录，文件名会自动附带提交次数。

如果显式指定：

```powershell
--out-dir evaluation_records\<题目名>
```

则记录写入指定目录。

如果没有指定 `--out-dir`，有工作区配置时默认输出目录为 `<records_dir>\<题目名>\`；无工作区配置时为 `evaluation_records\<题目名>\`。

记录写入：

```text
<records_dir>\<题目名>\<题目名>_diff_<时间戳>_submission_<次数>.md
```

提交次数规则：

- 不指定 `--submission` 时，对拍器会统计当前输出目录里已有的同题记录，自动取下一个编号；
- 指定 `--submission N` 时，直接使用 `N`；
- 如果输出目录换了，编号会按新目录里的已有记录重新计算。

记录包含：

- 元信息；
- 统计表；
- 每组输入；
- 题解输出；
- 用户输出；
- 双方耗时；
- 状态；
- 备注。

### 8.1 三类目录的写入责任

| 内容 | 目录 | 谁来写 | 是否自动 |
|---|---|---|---|
| 测试数据 `cases.json` | `<data_dir>\<题号>\cases.json` | 对拍器 | 旧流程 `--in-dir` / `--generator` 时自动写；router 不写 |
| 最终 `.in` | `<data_dir>\<题号>\*.in` | router | router 模式自动写 |
| 评测记录 | `<records_dir>\<题号>\` | 对拍器 | 默认自动写；可用 `--out-dir` 覆盖 |
| 讨论、Debug、优化记录 | `<discussion_dir>\<题号>\` | Agent 手动整理 | 对拍器不会写 |

注意：

- 对拍器只负责测试数据和评测记录；
- 聊天记录、讨论过程、Debug 过程不会由对拍器自动保存；
- Agent 需要自己把讨论内容整理成 Markdown，写入 `discussion_records\<题目名>\`；
- 当前版本不主动检测 MLE；如果需要内存限制，需要额外扩展。

状态含义：

| 状态 | 含义 |
|---|---|
| AC | 输出一致 |
| WA | 输出不一致 |
| TLE | 用户程序超时 |
| RE | 用户程序运行错误 |
| 参考TLE | 题解程序超时 |
| 参考RE | 题解程序运行错误 |

### 8.2 router 模式的写入行为

| 内容 | 落点 | 说明 |
|---|---|---|
| 最终 `.in` | `<data_dir>\<题号>\*.in` | 由 router 发布，目录内不应出现其它临时文件 |
| `cases.json` | **不写** | router 模式由 `--generator-exe` 触发，强制关闭 |
| 生成 manifest | `<records_dir>\<题号>\<题号>_generation_manifest_<时间戳>.json` | router 模式的数据清单：`status`（ready/ok/failed）、`run_seed`、`files[].in`（必须是 `.in` 文件名）与可选 `sha256`；对拍器只认 `status=ok` 且 `run_seed` 匹配的清单 |
| 评测记录 | `<records_dir>\<题号>\<题号>_diff_<时间戳>_submission_<次数>.md` | 元信息含数据来源 / 生成入口 / run_seed / manifest 路径 |

旧流程（`--in-dir` / `--generator`）行为不变：仍然写 `<data_dir>\<题号>\cases.json`。

router 失败时不会清理 `<data_dir>\<题号>\.tmp_<run_seed>\`，并在 stderr 打印 `[router error] 临时目录已保留: <路径>`；下次启动只清理带 `.router_tmp` 标记的历史 `.tmp_*`，无标记目录不碰。

manifest 里的路径只允许是 `output_dir` 下的纯文件名：出现绝对路径、子目录、`..`、重复项都会判失败；列出的 `.in` 读取失败或 `sha256` 不符同样判失败，均以 `[数据生成失败]` 呈现。

### 8.3 router 自己的日志行（`[coverage]` / `[verify]` / `[warn]`）

router 在生成阶段还会打这些行，它们**不是错误、不改退出码**：

| 行 | 通道 | 含义 |
|---|---|---|
| `[coverage] 候选 N = 覆盖 A + 否决 B + 跳过 C` | stdout | 覆盖率账本第一行：候选生成器总数如何被分解 |
| `[coverage] 规则 R 条 = 人工 M + 默认计划 P；目标 T 组，实际 G 组（repeat: auto -> …）` | stdout | 账本第二行：本轮为什么是 G 组 |
| `[coverage][warn] 实际 G 组 < 目标 T 组：…` | stdout | 人工样例不足且没有可补的候选（不阻塞） |
| `[coverage][legacy] 白名单模式，不保证全覆盖` | stdout | spec 未写 `generation.coverage`，走旧 `cases[]` 白名单 |
| `[coverage][exclude] <id>: <reason>` | stderr | 每条否决都会打，用来核对「减法」 |
| `[coverage][plan] <id>: repeat=N` | stderr | 默认计划补齐的每条规则 |
| `[coverage][skip] <id>: 不在候选集（kind 不符或生成器未编译）` | stderr | 否决清单里写了非候选 id（不报错） |
| `[coverage][skipped] --only 生效，覆盖率统计不完整` | stderr | `--only` 下账本数字会偏小，属正常 |
| `[coverage][evidence][warn] … 找不到: '…'` | stderr | 否决理由引用的原文不在题面里（只提示） |
| `[verify] N 份数据 / M 份互不相同` | stdout | 发布前唯一性统计 |
| `[warn] 存在 N-M 份重复数据，已放行（不阻塞发布）` + `[warn] 重复: a.in == b.in …` | stderr | 重复只告警：不改退出码、不写 manifest |

> ⚠️ **经对拍器运行时以上这些行都看不到**：router 成功时 `run_external_generator()` 直接返回 manifest 解析结果，
> 子进程的 stdout / stderr 都被丢弃（只有入口返回码非 0 时才打印合并后的 tail）。想看这些行请直接运行：

```powershell
python generator\router.py --spec <题目目录>\<题号>.generator.json `
  --output-dir <data_dir>\<题号> --seed 12345 `
  --manifest <records_dir>\<题号>\<题号>_manifest.json
```

因此端到端跑 `diff_runner` 时，只能靠 `[data-source]`、AC/非 AC 与评测记录里的 manifest 路径来判断，
**不要因为「没看到 `[verify]`」就判失败**。让这两行透传进 CLI 与记录是另一张工单（T-050）。

### 8.4 TLE 熔断

默认 `--tle-policy stop`：

- 题解 TLE / 参考 RE：立即熔断，剩余用例不再运行；
- 用户程序 TLE：累计 5 组后熔断，剩余用例不再运行；
- 评测记录会写入熔断原因、已执行 / 未执行用例数；
- `--tle-policy continue` 恢复为跑完全部用例。

## 九、工作区配置（v2，推荐）

现在优先使用工作区配置，不再把题目和产物都放在工具目录。

1. 工作区根目录放 `aioj.workspace.json`；模板为 `template.aioj.workspace.json`。
2. 配置字段：
   - `problems_dirs`：题目目录数组，按顺序查找第一个存在的 `<题号>/`；
   - `generators_dir`：生成器目录；
   - `data_dir`：测试数据目录；旧流程写 `cases.json`，router 模式写 `*.in`；
   - `records_dir`：评测记录输出目录；
   - `discussion_dir`：讨论整理目录；
   - `timeout`、`compiler`、`std`：默认编译/运行参数。
3. 推荐命令：

```powershell
python <工具目录>\diff_runner\diff_runner.py `
  --workspace-config <工作区>\aioj.workspace.json `
  --name <题号>
```

如果当前目录就是工作区根目录，可省略 `--workspace-config`。

4. 自动定位规则：
   - 题面：`<problems_dirs 命中的题目目录>/<题号>.md`（必填；缺失时直接返回退出码 `3`）
   - 用户代码：`<题号>.cpp`
   - 题解：`<题号>_correct.cpp`，找不到回退 `<题号>_solution.cpp`
   - 数据：显式 CLI > `<题号>/IN/*.in` > 默认 router > `<题号>_generator.exe` > `<generators_dir>` 或题目目录下的 `<题号>_generator.py`
5. 产物：
   - 旧流程：`<data_dir>/<题号>/cases.json`
   - router 模式：`<data_dir>/<题号>/*.in`、`<records_dir>/<题号>/<题号>_generation_manifest_<时间戳>.json`
   - 评测记录：`<records_dir>/<题号>/<题号>_diff_<时间戳>_submission_<次数>.md`
6. 新增可选参数：
   - `--dataset <名称>`：把测试数据和记录放进 `<题号>/<名称>/` 子目录（当前 router 模式的 `*.in` 与 manifest 路径不应用该子目录）；
   - `--cases-out <路径>`：显式指定 `cases.json` 输出路径，优先级高于 `--dataset`。
7. 旧命令（显式传 `--problem-md/--user/--correct/--in-dir/--generator`）仍然兼容。
8. 缺文件与参数错误的返回约定：
   - 题目文件缺失（题面 / 用户代码 / 题解两候选 / 题目目录本身）：输出 `[input-missing]`，stdout 与 stderr 各一份，返回退出码 `3`；缺失时**不编译、不运行、不写评测记录**；
   - 无工作区配置且无法自动定位题目文件：保持旧行为，打印错误并返回 `1`，不走 `[input-missing]`；
   - CLI 参数错误（如 `--badflag`）：打印 usage 与错误信息后返回 `1`；`2` 只表示“对拍完成但存在非 AC”。

## 十、失败输出对照

| 前缀 | 出现位置 | 含义 | 处理 |
|---|---|---|---|
| `[input-missing] ...` | 对拍器 stdout **和** stderr 各一份 | 对拍所需题目文件缺失：题目目录、题面、用户代码、题解（`_correct.cpp` 与 `_solution.cpp` 两个候选都列）；退出码 `3` | 补齐缺失文件，或显式传 `--problem-md` / `--user` / `--correct`；此时**不会编译、不会运行、不写评测记录** |
| `[data-source] ...` | 对拍器 stdout | 本次实际选中的数据来源 | 先确认是否选对；选错时显式传数据源参数 |
| `[数据生成失败]` | 对拍器 stderr | 外部生成入口（router 或 exe）失败，后面跟 `entry:` / `exit_code:`，以及一段 `--- router output (tail) ---`：router 的 **stdout 与 stderr 已合并**后的首尾片段，总长最多 2000 字符 | 按尾部信息修 `<题号>.generator.json` / `<题号>.cutter.py` / 生成器注册；此时**不会编译和运行**用户程序 |
| `[router error] ...` | router 输出（对拍器按合并后的首尾片段部分打印，不是原样透传） | 路由内部错误。带 `code=` 时为多行结构化输出：spec 非法（`invalid-schema` / `unknown-field` / `unknown-bind-key`）、生成器未注册（`unsupported-generator`，含 `coverage.exclude[].generator` 引用了未注册 id）或未编译（`generator-not-built`）、coverage 语义错误（`invalid-coverage`，用 `where=` 区分具体位置）、`--only` 无匹配、发布失败 | 先按 `code=` 分支处理：修 spec，或实现 / 编译 / 注册生成器；router 报错时对拍器不会静默回退。退出码不新增，仍为 `1` |
| `[retry] ...` | router stderr | 数据流级校验失败后的重试日志（最多 3 次） | 多为此前生成器输出 token 数与 `content[].count` 不符 |
| `[warn] ...` | router stderr（直接运行 router 时；经对拍器不可见） | **不是失败**：`[warn] 存在 N-M 份重复数据，已放行（不阻塞发布）` 表示发布前的唯一性统计发现重复数据，router 仍退出 `0` 并正常发布；`[warn] 重复: a.in == b.in …` 逐组列出重复文件 | 无需处理；可行域小于组数的题出现重复属正常，不要为此改 spec 或用 `repeat` 复制凑数 |

`[router error]` 带 `code=` 时是多行输出：`code=` / `message=` / 若干 `字段名=值` / `hint=`；字段值里的换行会被压成空格。对拍器在子进程侧把 router 的 stdout 与 stderr 合并成一路，再按首尾片段部分打印（首部最多 500 字符，总长最多 2000 字符），所以 `--- router output (tail) ---` 里两路内容会按产生顺序混排，且**不是完整输出**；需要完整日志时请直接运行 router。

排查顺序建议：先看有没有 `[input-missing]`（有就先补齐文件）-> 再看 `[data-source]` 是否选中预期来源 -> 再看 `[数据生成失败]` / `[router error]` 的尾部 -> 最后才怀疑用户代码。
