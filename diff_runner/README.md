# Diff Runner

通用对拍器。对拍器本身不写死任何题目、用户代码或题解代码，全部通过参数传入。

## 目录约定

- `diff_runner/`：对拍器（已拆分为 `diff_runner.py`、`config.py`、`data_class.py`、`data_generation.py`、`readmd.py` 等）
- `generator/`：数据生成路由层（router、cutter、校验、发布、C++ 生成器）
- `<data_dir>/`：测试数据，默认 `<工作区>/test_data`
- `<records_dir>/`：自动生成的评测记录，默认 `<工作区>/evaluation_records`
- `<discussion_dir>/`：题目讨论、Debug 过程整理成的 Markdown，默认 `<工作区>/discussion_records`

## 基本用法

```powershell
python diff_runner\diff_runner.py `
  --name UVA10364 `
  --problem-md UVA10364\UVA10364.md `
  --user UVA10364\UVA10364.cpp `
  --correct UVA10364\UVA10364_correct.cpp `
  --generator <generators_dir>\<题号>_generator.py `
  --seed 123 `
  --timeout 1
```

## 配置文件用法

```powershell
python diff_runner\diff_runner.py --config <配置文件>.json
```

配置文件中可以写：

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

相对路径按配置文件所在目录解析。

## 测试用例来源

显式来源（一次只能指定一个）：

```text
--cases <cases.json>
--in-dir <包含 .in 文件的目录>
--generator <python文件>
--generator-exe <router.py 或原生 exe>
```

未显式指定时，对拍器按以下优先级自动发现：

```text
<题目目录>/IN/*.in
> 工具目录/generator/router.py + <题目目录>/<题号>.generator.json
> <题目目录>/<题号>_generator.exe
> <generators_dir>/<题号>_generator.py
> <题目目录>/<题号>_generator.py
```

`--in-dir` / `--generator` 会按工作区配置保存到 `<data_dir>/<题号>/cases.json`；`--no-cases-json` 可关闭。router 模式只写 `<data_dir>/<题号>/*.in`，不写 `cases.json`；`--cases` 模式不写。

用户只需要：

- 有 `IN` 文件夹时，在里面放 `.in` 文件；
- 没有 `IN` 时，优先使用 router（`<题号>.generator.json` + `<题号>.cutter.py`）；没有 router 再使用生成器。

生成器格式：

```python
def generate_cases(seed=None):
    return [
        {"name": "样例1", "input": "..."},
    ]
```

## 输出

默认评测结果写入：

```text
<records_dir>/<题目名>/<题目名>_diff_<时间戳>_submission_<次数>.md
```

无工作区配置时，`<records_dir>` 默认为 `evaluation_records`。

不指定 `--submission` 时，对拍器会自动按当前输出目录里已有的同题记录递增提交次数。

记录中包含：

- 每组输入
- 题解输出
- 用户输出
- 双方耗时
- 状态：AC / WA / TLE / RE / 参考TLE / 参考RE 等
- 统计
- 数据来源 / 生成入口 / run_seed / manifest 路径（router 模式）
- 熔断原因 / 已执行 / 未执行用例（TLE 熔断时）

## 状态说明

- `AC`：输出一致
- `WA`：输出不一致
- `TLE`：用户程序超时
- `RE`：用户程序运行错误
- `参考TLE`：题解程序超时
- `参考RE`：题解程序运行错误

MLE 需要额外的内存监控；当前版本不主动检测 MLE。

TLE 熔断：默认 `--tle-policy stop`。参考 TLE / 参考 RE 立即停止；用户 TLE 达到 5 组后停止。使用 `--tle-policy continue` 可恢复为跑完全部用例。

## 退出码

| 退出码 | 含义 |
|---|---|
| `0` | 全部 AC |
| `1` | 一般错误：配置 / 编译 / 数据生成 / CLI 参数错误等 |
| `2` | 对拍完成但存在非 AC（`2` 只表示这一种情况） |
| `3` | 对拍所需题目文件缺失（详见 `AGENT_USAGE.md` 第十节的 `[input-missing]`） |

CLI 参数写错（如 `--badflag`）按一般错误返回 `1`，不再使用 argparse 默认的 `2`，避免与“非 AC”混淆。

## 工作区配置（推荐）

先复制模板：

```powershell
copy template.aioj.workspace.json aioj.workspace.json
```

然后只写 `--name` 调用：

```powershell
python <工具目录>\diff_runner\diff_runner.py --workspace-config aioj.workspace.json --name UVA10364
```

如果当前目录就是工作区根目录，可省略 `--workspace-config`。`problems_dirs` 支持数组，按顺序取第一个命中的 `<题号>/`；题解优先 `<题号>_correct.cpp`，找不到回退 `<题号>_solution.cpp`；数据来源按“显式 CLI > `IN/*.in` > router > 题目级 exe > 旧 Python 生成器”自动发现。产物默认写入配置中的 `data_dir`、`records_dir`；router 模式写 `*.in` 和 manifest，旧流程写 `cases.json`。
