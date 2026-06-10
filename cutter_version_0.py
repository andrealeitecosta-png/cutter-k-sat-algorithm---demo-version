from collections import defaultdict
from tqdm import tqdm
import json
import time


def parse_dimacs(text):
    clauses = []
    nvars = 0

    for line in text.splitlines():
        line = line.strip()

        if not line or line.startswith("c"):
            continue

        if line.startswith("p"):
            parts = line.split()
            nvars = int(parts[2])
            continue

        lits = [int(x) for x in line.split() if x != "0"]

        if lits:
            clauses.append(lits)

    return nvars, clauses


def diagnostic_ksat(dimacs_text, show_progress=True):

    t0 = time.perf_counter()

    nvars, clauses = parse_dimacs(dimacs_text)

    active = set(range(len(clauses)))

    residual = {
        i: set(c)
        for i, c in enumerate(clauses)
    }

    VS = set()

    # relatório técnico simples, sem alterar a lógica do solver
    stats = {
        "nvars": nvars,
        "clauses_initial": len(clauses),
        "clauses_final": None,
        "literals_initial": sum(len(c) for c in clauses),
        "literals_final": None,
        "clause_size_min": min((len(c) for c in clauses), default=0),
        "clause_size_max": max((len(c) for c in clauses), default=0),
        "clause_size_avg": (
            sum(len(c) for c in clauses) / len(clauses)
            if clauses else 0
        ),

        # contadores operacionais
        "rebuild_index_calls": 0,
        "active_clause_scans": 0,
        "residual_literal_scans": 0,
        "forced_pass_calls": 0,
        "main_loop_iterations": 0,
        "candidate_rounds": 0,
        "candidate_variables_scanned": 0,

        # escolhas
        "selected_total": 0,
        "selected_by_unit": 0,
        "selected_by_pure": 0,
        "selected_by_structural_order": 0,

        # eventos estruturais
        "unit_clauses_detected": 0,
        "pure_literals_detected": 0,
        "clauses_removed_as_satisfied": 0,
        "opposite_literals_removed_from_residual": 0,
        "blocked_opposite_attempts": 0,
        "empty_clauses_detected": 0,

        # estado
        "vs_final_size": 0,
        "vs_peak_size": 0,
        "result": "UNKNOWN",
        "elapsed_seconds": None,
        "operation_estimate": None,
    }

    def finish_report(result):
        stats["result"] = result
        stats["clauses_final"] = len(active)
        stats["literals_final"] = sum(len(residual[ci]) for ci in active)
        stats["vs_final_size"] = len(VS)
        stats["elapsed_seconds"] = time.perf_counter() - t0

        # estimativa simples e transparente: conta varreduras e atualizações principais
        stats["operation_estimate"] = (
            stats["active_clause_scans"]
            + stats["residual_literal_scans"]
            + stats["candidate_variables_scanned"]
            + stats["opposite_literals_removed_from_residual"]
            + stats["clauses_removed_as_satisfied"]
        )

    def rebuild_index():

        stats["rebuild_index_calls"] += 1

        occ = defaultdict(set)
        count = defaultdict(int)

        for ci in active:
            stats["active_clause_scans"] += 1
            for lit in residual[ci]:
                stats["residual_literal_scans"] += 1
                occ[lit].add(ci)
                count[lit] += 1

        return occ, count

    def select_literal(lit, source="structural_order"):

        nonlocal active, residual

        if -lit in VS:

            stats["blocked_opposite_attempts"] += 1

            bad = []

            for ci in active:

                if lit in residual[ci] or -lit in residual[ci]:

                    bad.append({
                        "clause_id": ci + 1,
                        "original_clause": clauses[ci],
                        "residual_clause": sorted(residual[ci]),
                        "blocked_by": sorted(VS)
                    })

            return False, bad

        VS.add(lit)

        stats["selected_total"] += 1
        stats["vs_peak_size"] = max(stats["vs_peak_size"], len(VS))

        if source == "unit":
            stats["selected_by_unit"] += 1
        elif source == "pure":
            stats["selected_by_pure"] += 1
        else:
            stats["selected_by_structural_order"] += 1

        occ, _ = rebuild_index()

        satisfied = set(occ.get(lit, set()))

        before_active = len(active)

        active -= satisfied

        removed = before_active - len(active)
        stats["clauses_removed_as_satisfied"] += removed

        for ci in list(occ.get(-lit, set())):

            if ci in active:

                if -lit in residual[ci]:
                    residual[ci].discard(-lit)
                    stats["opposite_literals_removed_from_residual"] += 1

                if not residual[ci]:

                    stats["empty_clauses_detected"] += 1

                    return False, [{
                        "clause_id": ci + 1,
                        "original_clause": clauses[ci],
                        "empty_after_blocking": -lit,
                        "blocked_by": sorted(VS)
                    }]

        return True, removed

    def forced_pass():

        stats["forced_pass_calls"] += 1

        changed = True

        while changed:

            changed = False

            occ, count = rebuild_index()

            # unitárias

            for ci in list(active):

                if len(residual[ci]) == 0:

                    stats["empty_clauses_detected"] += 1

                    return False, [{
                        "clause_id": ci + 1,
                        "original_clause": clauses[ci],
                        "blocked_by": sorted(VS)
                    }]

                if len(residual[ci]) == 1:

                    stats["unit_clauses_detected"] += 1

                    lit = next(iter(residual[ci]))

                    ok, info = select_literal(lit, source="unit")

                    if not ok:
                        return False, info

                    pbar.update(info)

                    changed = True
                    break

            if changed:
                continue

            # literais puros

            all_lits = set()

            for ci in active:
                stats["active_clause_scans"] += 1
                all_lits |= residual[ci]
                stats["residual_literal_scans"] += len(residual[ci])

            for lit in sorted(all_lits, key=lambda x: (abs(x), x)):

                if count[lit] > 0 and count[-lit] == 0:

                    stats["pure_literals_detected"] += 1

                    ok, info = select_literal(lit, source="pure")

                    if not ok:
                        return False, info

                    pbar.update(info)

                    changed = True
                    break

        return True, None

    pbar = tqdm(
        total=len(active),
        desc="Cláusulas restantes",
        disable=not show_progress
    )

    ok, info = forced_pass()

    if not ok:

        pbar.close()
        finish_report("UNSAT_DIAGNOSTIC")

        return json.dumps({
            "result": "UNSAT_DIAGNOSTIC",
            "VS": sorted(VS, key=lambda x: (abs(x), x)),
            "empty_clause": info,
            "technical_report": stats
        }, indent=2)

    while active:

        stats["main_loop_iterations"] += 1

        occ, count = rebuild_index()

        candidates = []

        stats["candidate_rounds"] += 1

        for x in range(1, nvars + 1):

            stats["candidate_variables_scanned"] += 1

            px = count[x]
            nx = count[-x]

            if px == 0 and nx == 0:
                continue

            # s1/s2 por incidência

            if nx > px:
                chosen = -x
            else:
                chosen = x

            delta = count[chosen] - count[-chosen]

            candidates.append((
                delta,
                count[chosen],
                -abs(chosen),
                chosen
            ))

        if not candidates:
            break

        candidates.sort(reverse=True)

        lit = candidates[0][3]

        ok, info = select_literal(lit, source="structural_order")

        if not ok:

            pbar.close()
            finish_report("UNSAT_DIAGNOSTIC")

            return json.dumps({
                "result": "UNSAT_DIAGNOSTIC",
                "VS": sorted(VS, key=lambda x: (abs(x), x)),
                "empty_clause": info,
                "technical_report": stats
            }, indent=2)

        pbar.update(info)

        ok, info = forced_pass()

        if not ok:

            pbar.close()
            finish_report("UNSAT_DIAGNOSTIC")

            return json.dumps({
                "result": "UNSAT_DIAGNOSTIC",
                "VS": sorted(VS, key=lambda x: (abs(x), x)),
                "empty_clause": info,
                "technical_report": stats
            }, indent=2)

    pbar.close()

    if not active:

        finish_report("SAT_DIAGNOSTIC")

        return json.dumps({
            "result": "SAT_DIAGNOSTIC",
            "VS": sorted(VS, key=lambda x: (abs(x), x)),
            "remaining_clauses": 0,
            "technical_report": stats
        }, indent=2)

    finish_report("UNRESOLVED_DIAGNOSTIC")

    return json.dumps({
        "result": "UNRESOLVED_DIAGNOSTIC",
        "VS": sorted(VS, key=lambda x: (abs(x), x)),
        "remaining_clauses": len(active),
        "active_clause_ids": sorted([i + 1 for i in active]),
        "technical_report": stats
    }, indent=2)


if __name__ == "__main__":
    with open("2fixed.cnf", "r", encoding="utf-8") as f:
        dimacs = f.read()

    resultado = diagnostic_ksat(dimacs)

    print(resultado)

    with open("resultado.json", "w", encoding="utf-8") as out:
        out.write(resultado)

    print("JSON salvo em resultado.json")
