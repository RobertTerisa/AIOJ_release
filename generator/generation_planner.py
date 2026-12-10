from __future__ import annotations

import sys
from typing import Any

from bind import eval_int, norm_range
from expr import names_in
from models import DiagnosticError, ProblemSpec
from registry import list_generators


# 基础权重：每个生成器的固定配额。生成器不可用时该配额直接消失，不转移。
_NORMAL_BASE = {
    "seq_random_small": 12,
    "seq_random_large": 10,
    "seq_increasing": 4,
    "seq_decreasing": 4,
    "seq_all_equal": 7,
    "seq_bimodal": 8,
}

# 每个生成器要覆盖的范围桶。
_BUCKET_ORDER = {
    "seq_random_small": ("small", "medium"),
    "seq_random_large": ("large", "random"),
    "seq_increasing": ("small", "medium"),
    "seq_decreasing": ("small", "medium"),
    "seq_all_equal": ("small", "medium", "large", "random"),
    "seq_bimodal": ("small", "medium", "large", "random"),
}

# 方案A：极端 profile 按语义能力匹配，只在同语义生成器里选；
# 没有 capable 生成器就 drop，不用随机生成器冒充。
# 元组：name, size_bucket, value_bucket, other_bucket, preference[]
_EXTREME_PROFILES = (
    ("extreme-all-min", "min", "min", "min",
     ("seq_random_small", "seq_random_large", "seq_all_equal",
      "seq_bimodal", "seq_increasing", "seq_decreasing")),
    ("extreme-all-max", "max", "max", "max",
     ("seq_random_large", "seq_random_small", "seq_all_equal",
      "seq_bimodal", "seq_increasing", "seq_decreasing")),
    ("extreme-all-equal-max-size", "max", None, None,
     ("seq_all_equal",)),
    ("extreme-bimodal-max-size", "max", None, None,
     ("seq_bimodal",)),
    ("extreme-size-max-value-min", "max", "min", "min",
     ("seq_random_large", "seq_random_small", "seq_all_equal",
      "seq_bimodal", "seq_increasing", "seq_decreasing")),
)

_ORDERED_GENERATORS = {"seq_increasing", "seq_decreasing"}


def _expr_names(value: Any) -> set[str]:
    if isinstance(value, bool) or isinstance(value, int):
        return set()
    if isinstance(value, dict):
        if "expr" in value:
            return names_in(value["expr"])
        out: set[str] = set()
        if "min" in value:
            out |= names_in(value["min"])
        if "max" in value:
            out |= names_in(value["max"])
        return out
    return names_in(value)


def _roles(spec: ProblemSpec) -> tuple[set[str], set[str], set[str]]:
    size_vars: set[str] = set()
    value_vars: set[str] = set()
    for arr in spec.constraints.get("arrays", []):
        size_vars |= _expr_names(arr.get("length", 0))
        value_vars |= _expr_names(arr.get("min", 0))
        value_vars |= _expr_names(arr.get("max", 10**9))
    all_vars = set(spec.constraints.get("variables", {}))
    return size_vars, value_vars, all_vars - size_vars - value_vars


def _bucket_range(value: Any, bucket: str) -> dict[str, Any]:
    lo, hi = norm_range(value)
    if bucket == "min":
        return {"min": lo, "max": lo}
    if bucket == "max":
        return {"min": hi, "max": hi}
    if bucket == "random":
        return {"min": lo, "max": hi}
    span = f"(({hi}) - ({lo}))"
    if bucket == "small":
        return {"min": lo, "max": f"({lo}) + {span} // 10"}
    if bucket == "medium":
        return {"min": lo, "max": f"({lo}) + {span} // 2"}
    if bucket == "large":
        return {"min": f"({lo}) + {span} // 2", "max": hi}
    raise DiagnosticError(
        "generation-plan-invalid",
        f"未知 bucket: {bucket}",
        bucket=bucket,
    )


def _simple_name(value: Any) -> str | None:
    if isinstance(value, str) and names_in(value) == {value}:
        return value
    return None


def _max_env(spec: ProblemSpec, bind: dict[str, Any]) -> dict[str, int] | None:
    """把 bind 的每个上界求成整数；用于计算 length 表达式的最大可能值。"""
    variables = dict(spec.constraints.get("variables", {}))
    merged = dict(variables)
    merged.update(bind)
    env: dict[str, int] = {}
    pending = dict(merged)
    while pending:
        progressed = False
        for name in list(pending):
            lo, hi = norm_range(pending[name])
            deps = names_in(lo) | names_in(hi)
            if not deps <= set(env):
                continue
            try:
                env[name] = eval_int(hi, env)
            except Exception:
                return None
            del pending[name]
            progressed = True
        if not progressed:
            return None
    return env


def _ordered_bind(spec: ProblemSpec, bucket: str) -> dict[str, Any] | None:
    """为严格递增/递减构造安全 bind。

    支持 length 为整数或任意可静态求值的表达式；先构造 bind，
    再用 bind 的上界环境逐个数组校验 span >= 实际最大长度 - 1。
    """
    arrays = spec.constraints.get("arrays", [])
    variables = spec.constraints.get("variables", {})
    if not arrays:
        return None

    size_vars: set[str] = set()
    lower_fix: dict[str, Any] = {}
    upper_fix: dict[str, Any] = {}

    for arr in arrays:
        size_vars |= _expr_names(arr.get("length", 0))
        min_value = arr.get("min", 0)
        max_value = arr.get("max", 10**9)
        lo_name = _simple_name(min_value)
        hi_name = _simple_name(max_value)

        if isinstance(min_value, int):
            low_expr: Any = min_value
        elif lo_name is not None and lo_name in variables:
            low_expr = norm_range(variables[lo_name])[0]
            old = lower_fix.get(lo_name)
            if old is not None and old != low_expr:
                return None
            lower_fix[lo_name] = low_expr
        else:
            return None

        if isinstance(max_value, int):
            high_expr: Any = max_value
        elif hi_name is not None and hi_name in variables:
            high_expr = norm_range(variables[hi_name])[1]
            old = upper_fix.get(hi_name)
            if old is not None and old != high_expr:
                return None
            upper_fix[hi_name] = high_expr
        else:
            return None

        if not isinstance(low_expr, int) or not isinstance(high_expr, int):
            return None

    if size_vars & (set(lower_fix) | set(upper_fix)):
        return None
    for name in set(lower_fix) & set(upper_fix):
        if lower_fix[name] != upper_fix[name]:
            return None

    bind: dict[str, Any] = {}
    for name in size_vars:
        var = variables.get(name)
        if var is None:
            return None
        bind[name] = _bucket_range(var, bucket)
    for name, expr in lower_fix.items():
        bind[name] = {"min": expr, "max": expr}
    for name, expr in upper_fix.items():
        bind[name] = {"min": expr, "max": expr}
    bind = _apply_relations(spec, bind)

    upper = _max_env(spec, bind)
    if upper is None:
        return None
    for arr in arrays:
        try:
            length = eval_int(arr.get("length", 0), upper)
            lo = eval_int(arr.get("min", 0), upper)
            hi = eval_int(arr.get("max", 10**9), upper)
        except Exception:
            return None
        if hi < lo or hi - lo < length - 1:
            return None
    return bind


def _declared_bind(spec: ProblemSpec, name: str) -> dict[str, Any] | None:
    var = spec.constraints.get("variables", {}).get(name)
    if var is None:
        return None
    lo, hi = norm_range(var)
    return {"min": lo, "max": hi}


def _relations(spec: ProblemSpec) -> list[tuple[str, str, str]]:
    """返回规范化后的 (a, op, b)，语义为 a op b；op 只保留 <= / <。"""
    raw = list(spec.constraints.get("relations", []))
    for arr in spec.constraints.get("arrays", []):
        lo_name = _simple_name(arr.get("min", 0))
        hi_name = _simple_name(arr.get("max", 10**9))
        if lo_name and hi_name and lo_name != hi_name:
            raw.append({"left": lo_name, "op": "<=", "right": hi_name})

    out: list[tuple[str, str, str]] = []
    for item in raw:
        a, op, b = item["left"], item["op"], item["right"]
        if op == ">=":
            a, b, op = b, a, "<="
        elif op == ">":
            a, b, op = b, a, "<"
        out.append((a, op, b))
    return out


def _topo_rank(names: set[str], edges: list[tuple[str, str]]) -> dict[str, int]:
    indeg = {n: 0 for n in names}
    adj: dict[str, list[str]] = {n: [] for n in names}
    for a, b in edges:
        adj[a].append(b)
        indeg[b] += 1
    queue = sorted(n for n in names if indeg[n] == 0)
    rank: dict[str, int] = {}
    while queue:
        n = queue.pop(0)
        rank[n] = len(rank)
        for m in adj[n]:
            indeg[m] -= 1
            if indeg[m] == 0:
                queue.append(m)
        queue.sort()
    if len(rank) != len(names):
        raise DiagnosticError(
            "generation-plan-invalid",
            "constraints.relations 存在环，无法生成有序 bind",
        )
    return rank


def _fixed_values(spec: ProblemSpec, bind: dict[str, Any]) -> dict[str, int] | None:
    """关系变量是否全部被 bind 固定成单个整数；不是则返回 None。"""
    rels = _relations(spec)
    names = {x for a, _, b in rels for x in (a, b)}
    values: dict[str, int] = {}
    for name in names:
        value = bind.get(name)
        if value is None:
            value = _declared_bind(spec, name)
        if value is None:
            return None
        lo, hi = norm_range(value)
        try:
            lo_i, hi_i = eval_int(lo, {}), eval_int(hi, {})
        except Exception:
            return None
        if lo_i != hi_i:
            return None
        values[name] = lo_i
    return values


def _spread_fixed_relations(
    spec: ProblemSpec, bind: dict[str, Any]
) -> dict[str, Any] | None:
    """严格关系下给固定值做最小偏移；不适用时返回 None。

    例如 E1 全 min 遇到 a<b<c：固定值都是 1，偏移后变成 1,2,3；
    E2 全 max 则变成 max-2,max-1,max。偏移后仍必须在声明范围内。
    """
    values = _fixed_values(spec, bind)
    if values is None:
        return None
    rels = _relations(spec)
    names = set(values)
    rank = _topo_rank(names, [(a, b) for a, _, b in rels])
    shifted = dict(values)
    for a, op, b in sorted(rels, key=lambda r: rank[r[0]]):
        delta = 1 if op == "<" else 0
        shifted[b] = max(shifted[b], shifted[a] + delta)

    declared: dict[str, tuple[int, int]] = {}
    for name in names:
        lo, hi = norm_range(spec.constraints["variables"][name])
        try:
            declared[name] = (eval_int(lo, {}), eval_int(hi, {}))
        except Exception:
            return None
    low_need = max(declared[n][0] - shifted[n] for n in names)
    high_need = min(declared[n][1] - shifted[n] for n in names)
    if low_need > high_need:
        raise DiagnosticError(
            "generation-plan-infeasible",
            "变量关系在声明范围内不可行",
            variables=", ".join(sorted(names)),
        )
    if low_need <= 0 <= high_need:
        offset = 0
    elif high_need < 0:
        offset = high_need
    else:
        offset = low_need
    out = dict(bind)
    for name, value in shifted.items():
        out[name] = {"min": value + offset, "max": value + offset}
    return out


def _dep_cycle(names: set[str],
               ranges: dict[str, tuple[Any, Any]]) -> bool:
    """bind 表达式之间是否存在循环依赖（含自引用）。

    第一遍收紧左侧变量上界时，会写出「引用右侧上界」的表达式；若右侧上界
    本身引用了左侧（例如 arrays.min="kmin" 让 kmax 的 min 也写成 kmin），
    就会造出自引用 min((0), (kmin))，bind_vars() 永远解不出来。
    """
    deps = {n: (names_in(ranges[n][0]) | names_in(ranges[n][1])) & names
            for n in names}
    state: dict[str, int] = {}

    def visit(n: str) -> bool:
        mark = state.get(n, 0)
        if mark == 1:      # 回到递归栈上：成环
            return True
        if mark == 2:      # 已完成，无环
            return False
        state[n] = 1
        for m in sorted(deps[n]):
            if visit(m):
                return True
        state[n] = 2
        return False

    return any(visit(n) for n in sorted(deps))


def _apply_relations(spec: ProblemSpec, bind: dict[str, Any]) -> dict[str, Any]:
    rels = _relations(spec)
    if not rels:
        return bind

    spread = _spread_fixed_relations(spec, bind)
    if spread is not None:
        return spread

    names = {x for a, _, b in rels for x in (a, b)}
    ranges: dict[str, tuple[Any, Any]] = {}
    for name in names:
        value = bind.get(name)
        if value is None:
            value = _declared_bind(spec, name)
        if value is None:
            raise DiagnosticError(
                "generation-plan-invalid",
                f"关系引用了未声明变量: {name}",
                variable=name,
            )
        ranges[name] = norm_range(value)

    rank = _topo_rank(names, [(a, b) for a, _, b in rels])
    pre_tighten = dict(ranges)

    # 第一遍：从后往前收紧左侧变量的上界，保证区间有交集。
    for a, op, b in sorted(rels, key=lambda r: rank[r[0]], reverse=True):
        alo, ahi = ranges[a]
        _, bhi = ranges[b]
        if op == "<=":
            ranges[a] = (alo, f"min(({ahi}), ({bhi}))")
        else:
            ranges[a] = (alo, f"min(({ahi}), ({bhi}) - 1)")

    if _dep_cycle(names, ranges):
        # 上界收紧引入了环：放弃这一遍，只保留下界收紧（第二遍）。
        # 第二遍的依赖方向与关系 DAG 同向，只要关系本身无环就不会成环。
        ranges = pre_tighten

    # 第二遍：从前往后给右侧变量加下界，实际取值时自动满足关系。
    for a, op, b in sorted(rels, key=lambda r: rank[r[0]]):
        _, ahi = ranges[a]
        blo, bhi = ranges[b]
        if op == "<=":
            ranges[b] = (f"max(({blo}), ({a}))", bhi)
        else:
            ranges[b] = (f"max(({blo}), ({a}) + 1)", bhi)

    if _dep_cycle(names, ranges):
        # 关系 DAG 已在 load_spec() 校验无环；走到这里说明声明范围本身有环，
        # 任何 bind 都无法解析，按不可行处理（极端 profile 会被 drop）。
        raise DiagnosticError(
            "generation-plan-infeasible",
            "变量范围表达式互相引用，无法生成 bind",
            variables=", ".join(sorted(names)),
        )

    out = dict(bind)
    for name, (lo, hi) in ranges.items():
        out[name] = {"min": lo, "max": hi}
    return out


def _bind_for_roles(spec: ProblemSpec, size_bucket: str | None,
                    value_bucket: str | None,
                    other_bucket: str | None) -> dict[str, Any]:
    variables = spec.constraints.get("variables", {})
    size_vars, value_vars, other_vars = _roles(spec)
    bind: dict[str, Any] = {}
    for names, bucket in (
        (size_vars, size_bucket),
        (value_vars, value_bucket),
        (other_vars, other_bucket),
    ):
        if bucket is None:
            continue
        for name in names:
            if name not in variables:
                raise DiagnosticError(
                    "generation-plan-invalid",
                    f"角色变量未在 constraints.variables 中声明: {name}",
                    variable=name,
                )
            bind[name] = _bucket_range(variables[name], bucket)
    return _apply_relations(spec, bind)


def _split(total: int, buckets: tuple[str, ...]) -> list[int]:
    base, rem = divmod(total, len(buckets))
    return [base + (1 if i < rem else 0) for i in range(len(buckets))]


def _plannable(spec: ProblemSpec, gid: str) -> bool:
    if gid in _ORDERED_GENERATORS:
        return (_ordered_bind(spec, "small") is not None
                and _ordered_bind(spec, "medium") is not None)
    return True


def _normal_cases(spec: ProblemSpec, weights: dict[str, int]) -> list[dict[str, Any]]:
    """普通配额：生成器不可用时直接扣掉，不转给其它生成器。"""
    cases: list[dict[str, Any]] = []
    for gid, total in weights.items():
        buckets = _BUCKET_ORDER[gid]
        counts = _split(total, buckets)
        for bucket, count in zip(buckets, counts):
            if count <= 0:
                continue
            case: dict[str, Any] = {
                "generator": gid,
                "repeat": count,
                "scale": bucket,
                "name": f"normal-{gid}-{bucket}",
            }
            if gid in _ORDERED_GENERATORS:
                bind = _ordered_bind(spec, bucket)
                if bind is None:
                    # 理论上 _plannable 已过滤；真出现时按方案A直接丢弃该配额。
                    print(f"[plan][drop] generator={gid} bucket={bucket} "
                          f"reason=unsafe-bind", file=sys.stderr)
                    continue
                case["scale"] = "random"
                case["bind"] = bind
            elif _relations(spec):
                case["bind"] = _apply_relations(spec, {})
            cases.append(case)
    return cases


def _extreme_bind(spec: ProblemSpec, gid: str, size_bucket: str | None,
                  value_bucket: str | None,
                  other_bucket: str | None) -> dict[str, Any] | None:
    if gid in _ORDERED_GENERATORS:
        # ordered 生成器只要 size bucket 能构造出安全 span 即可；
        # array 的 min/max 由 _ordered_bind 固定到声明范围的端点。
        return _ordered_bind(spec, size_bucket)
    return _bind_for_roles(spec, size_bucket, value_bucket, other_bucket)


def _extreme_cases(spec: ProblemSpec,
                   candidates: list[str]) -> list[dict[str, Any]]:
    """方案A：每个极端 profile 只在同语义生成器里选；没有就 drop。"""
    cases: list[dict[str, Any]] = []
    for name, size_bucket, value_bucket, other_bucket, prefs in _EXTREME_PROFILES:
        picked = False
        for gid in prefs:
            if gid not in candidates:
                continue
            try:
                bind = _extreme_bind(
                    spec, gid, size_bucket, value_bucket, other_bucket
                )
            except DiagnosticError as exc:
                if exc.code != "generation-plan-infeasible":
                    raise
                continue
            if bind is None:
                continue
            cases.append({
                "generator": gid,
                "repeat": 1,
                "scale": "random",
                "name": f"{name}-{gid}",
                "bind": bind,
            })
            picked = True
            break
        if not picked:
            print(f"[plan][drop] profile={name} reason=no-capable-generator",
                  file=sys.stderr)
    return cases


def plan_generation(spec: ProblemSpec) -> dict[str, Any]:
    """v3 的唯一 generation 来源：默认全量 + 显式排除 + 代码权重。"""
    if spec.kind != "sequence":
        raise DiagnosticError(
            "generation-plan-unsupported-kind",
            f"当前 v3 自动规划只支持 sequence，收到 {spec.kind}",
            kind=spec.kind,
            hint="请先在 generation_planner.py 中为该 kind 增加明确策略",
        )

    registered = [g.id for g in list_generators() if g.kind == spec.kind]
    excluded = set(spec.generator_excluded)
    unsupported = [
        g for g in registered if g not in _NORMAL_BASE and g not in excluded
    ]
    if unsupported:
        raise DiagnosticError(
            "generation-plan-unsupported-generator",
            "registry 中这些生成器未实现 planner 策略，且未被 generator_excluded 排除",
            generator=", ".join(unsupported),
            hint="请为这些生成器补充 generation_planner.py 策略，或在 generator_excluded 中显式排除",
        )

    candidates = [
        g for g in registered
        if g not in excluded and _plannable(spec, g)
    ]
    if not candidates:
        raise DiagnosticError(
            "generation-plan-no-generators",
            "generator_excluded 排除后没有可规划的生成器",
            excluded=", ".join(sorted(excluded)) or "<none>",
        )

    # 方案A：不可用生成器的普通配额直接扣掉，不转移。
    weights = {g: _NORMAL_BASE[g] for g in candidates}
    cases = _normal_cases(spec, weights)
    cases.extend(_extreme_cases(spec, candidates))
    if not cases:
        raise DiagnosticError(
            "generation-plan-no-generators",
            "排除后没有能产出任何用例的生成器",
            excluded=", ".join(sorted(excluded)) or "<none>",
        )

    generation: dict[str, Any] = {"cases": cases}
    case_count = spec.input_format.get("case_count", {})
    if case_count.get("emit") == "explicit":
        if "range" not in case_count:
            raise DiagnosticError(
                "generation-plan-invalid",
                "case_count.emit=explicit 时必须在 case_count.range 声明 T 的范围",
                where="input_format.case_count.range",
            )
        generation["multi_case"] = {"T": case_count["range"]}
    return generation
