from collections import defaultdict


def build_recommendations(devices, readings):
    by_device = defaultdict(list)
    for reading in readings:
        by_device[reading["device_id"]].append(reading)

    recommendations = []
    for device in devices:
        samples = by_device.get(device["id"], [])
        if not samples:
            continue
        avg_power = sum(item["power_kw"] for item in samples) / len(samples)
        avg_pf = sum(item["power_factor"] for item in samples) / len(samples)
        avg_temp = sum(item["temperature_c"] for item in samples) / len(samples)
        utilization = avg_power / max(device["rated_power"], 0.1)

        if utilization > 0.82:
            savings = round(avg_power * 0.12 * 24 * 30, 1)
            recommendations.append(
                {
                    "device_id": device["id"],
                    "device_name": device["name"],
                    "priority": "high",
                    "title": "Reduce sustained peak load",
                    "description": (
                        f"Average utilization is {utilization:.0%}. Stagger operation "
                        "or apply a demand limit during peak periods."
                    ),
                    "estimated_savings_kwh_month": savings,
                }
            )
        if avg_pf < 0.9:
            savings = round(avg_power * 0.06 * 24 * 30, 1)
            recommendations.append(
                {
                    "device_id": device["id"],
                    "device_name": device["name"],
                    "priority": "medium",
                    "title": "Correct low power factor",
                    "description": (
                        f"Average power factor is {avg_pf:.2f}. Inspect inductive loads "
                        "and consider power-factor correction."
                    ),
                    "estimated_savings_kwh_month": savings,
                }
            )
        if avg_temp > 36:
            recommendations.append(
                {
                    "device_id": device["id"],
                    "device_name": device["name"],
                    "priority": "high",
                    "title": "Investigate excess heat",
                    "description": (
                        f"Average enclosure temperature is {avg_temp:.1f} C. Check "
                        "ventilation, filters, and mechanical loading."
                    ),
                    "estimated_savings_kwh_month": round(avg_power * 0.04 * 720, 1),
                }
            )

    recommendations.sort(
        key=lambda item: (
            item["priority"] != "high",
            -item["estimated_savings_kwh_month"],
        )
    )
    return recommendations[:8]

