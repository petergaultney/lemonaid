"""One line per limit window: usage, pace, projection, and reset. A window judged against a typical
week also shows the clock's pace and projection."""

import dataclasses

from . import color, pace, samples, settings


def _clock(s: samples.Sample) -> samples.Sample:
    return dataclasses.replace(s, curve=None)


def _used(s: samples.Sample, now: float, config: settings.UsageConfig, use_color: bool) -> str:
    ratio = color.pace_ratio(s, now, config)
    clock = color.pace_ratio(_clock(s), now, config) if s.curve else None
    text = f"{s.used_percent:g}% used"
    if ratio is not None:
        text += f" (pace {ratio:.2f}x" + (f", clock {clock:.2f}x)" if clock is not None else ")")
    if not use_color:
        return text

    return color.paint(
        text, None if ratio is None else color.pace_rgb(ratio, config.pace_color_ratios)
    )


def _projection(
    s: samples.Sample, now: float, config: settings.UsageConfig, use_color: bool
) -> str:
    p = pace.pace(s, now, config)
    if not p:
        return ""

    text = f"projected {p.projected_percent:.0f}% at reset"
    notes = []
    if p.projected_range:
        low, high = p.projected_range
        notes.append(f"past weeks {low:.0f}-{high:.0f}%")
    if s.curve and (clock := pace.pace(_clock(s), now, config)):
        notes.append(f"clock {clock.projected_percent:.0f}%")
    if notes:
        text += f" ({', '.join(notes)})"
    if p.projected_percent > 100:
        text += f", runs out {pace.clock(p.runout_at)}"

    return color.paint(text, color.projection_rgb(p.projected_percent)) if use_color else text


def _elapsed(s: samples.Sample, now: float) -> str:
    text = f"{pace.elapsed_label(s)} {pace.elapsed_percent(s, now):.0f}%"

    return f"{text} (clock {pace.clock_elapsed_percent(s, now):.0f}%)" if s.curve else text


def lines(
    current: dict[str, samples.Sample],
    now: float,
    config: settings.UsageConfig,
    use_color: bool,
) -> list[str]:
    return [
        ", ".join(
            part
            for part in (
                f"{key}: {_used(s, now, config, use_color)}",
                _elapsed(s, now),
                _projection(s, now, config, use_color),
                f"resets {pace.resets(s, now)}",
            )
            if part
        )
        for key, s in current.items()
    ]
