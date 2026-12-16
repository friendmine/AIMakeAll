def recipe():
    corners = ["max_ss_100C_1v60", "min_ff_n40C_1v95", "nom_tt_025C_1v80"]
    return dict(
        RSZ_CORNERS=corners,
        PNR_CORNERS=corners,
        RUN_POST_GRT_DESIGN_REPAIR=True,
        GRT_DESIGN_REPAIR_MAX_CAP_PCT=40,
        GRT_DESIGN_REPAIR_MAX_SLEW_PCT=40,
        DESIGN_REPAIR_MAX_CAP_PCT=40,
        DESIGN_REPAIR_MAX_SLEW_PCT=40,
    )


def energy(watts, cycles, period_ns):
    if min(watts, cycles, period_ns) <= 0:
        raise ValueError("invalid task")
    return watts * cycles * period_ns
