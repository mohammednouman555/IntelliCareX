import random
from dataclasses import dataclass

import simpy

from app.services.workforce_service import optimize_scenario_workforce


SIMULATION_HOURS = 24

@dataclass
class PatientResult:
    department: str
    wait_minutes: float
    service_minutes: float


class DepartmentSimulation:
    def __init__(
        self,
        env: simpy.Environment,
        department: str,
        configuration: dict,
    ):
        self.env = env
        self.department = department
        self.configuration = configuration

        self.resource = simpy.Resource(
            env,
            capacity=configuration["resources"],
        )

        self.results: list[PatientResult] = []
        self.queue_samples: list[int] = []

        self.arrived = 0
        self.completed = 0

    def patient(self, patient_id: int):
        self.arrived += 1

        arrival_time = self.env.now

        self.queue_samples.append(
            len(self.resource.queue)
        )

        with self.resource.request() as request:
            yield request

            wait_minutes = (
                self.env.now - arrival_time
            ) * 60

            service_minutes = (
                self.configuration["service_minutes"]
            )

            yield self.env.timeout(
                service_minutes / 60
            )

            self.completed += 1

            self.results.append(
                PatientResult(
                    department=self.department,
                    wait_minutes=wait_minutes,
                    service_minutes=service_minutes,
                )
            )


def patient_arrival_process(
    env: simpy.Environment,
    simulation: DepartmentSimulation,
):
    patient_id = 0

    while True:
        arrival_rate = simulation.configuration[
            "arrival_rate"
        ]

        interval = random.expovariate(
            arrival_rate
        )

        yield env.timeout(interval)

        patient_id += 1

        env.process(
            simulation.patient(
                patient_id
            )
        )


def _build_department_results(
    simulations: dict[str, DepartmentSimulation],
    simulation_duration_hours: int,
) -> tuple[list[dict], int, int, float, float]:
    department_results = []

    total_arrived = 0
    total_completed = 0

    all_wait_times = []
    all_utilization = []

    for department, simulation in simulations.items():
        results = simulation.results

        total_arrived += simulation.arrived
        total_completed += simulation.completed

        if results:
            average_wait = (
                sum(
                    result.wait_minutes
                    for result in results
                )
                / len(results)
            )
        else:
            average_wait = 0.0

        if simulation.queue_samples:
            average_queue = (
                sum(
                    simulation.queue_samples
                )
                / len(
                    simulation.queue_samples
                )
            )
        else:
            average_queue = 0.0

        service_capacity = (
            simulation.configuration["resources"]
            * simulation_duration_hours
            * 60
        )

        total_service_time = sum(
            result.service_minutes
            for result in results
        )

        if service_capacity > 0:
            utilization = (
                total_service_time
                / service_capacity
                * 100
            )
        else:
            utilization = 0.0

        utilization = min(
            utilization,
            100.0,
        )

        all_wait_times.extend(
            result.wait_minutes
            for result in results
        )

        all_utilization.append(
            utilization
        )

        department_results.append(
            {
                "department": department,
                "patients_arrived": simulation.arrived,
                "patients_completed": simulation.completed,
                "average_wait_minutes": round(
                    average_wait,
                    2,
                ),
                "average_queue_length": round(
                    average_queue,
                    2,
                ),
                "resource_utilization_percentage": round(
                    utilization,
                    2,
                ),
            }
        )

    average_wait = (
        sum(all_wait_times)
        / len(all_wait_times)
        if all_wait_times
        else 0.0
    )

    overall_utilization = (
        sum(all_utilization)
        / len(all_utilization)
        if all_utilization
        else 0.0
    )

    return (
        department_results,
        total_arrived,
        total_completed,
        average_wait,
        overall_utilization,
    )


def _baseline_configurations(baseline: dict) -> dict[str, dict]:
    """Convert the shared database baseline into simulation configurations."""
    if not baseline or not baseline.get("departments"):
        raise ValueError("A valid hospital baseline is required.")

    configurations = {}

    for item in baseline["departments"]:
        name = item.get("department")
        configuration = item.get("configuration")

        if not name or not isinstance(configuration, dict):
            raise ValueError(
                "Each baseline department must include a name and configuration."
            )

        arrival_rate = float(configuration.get("arrival_rate", 0))
        service_minutes = float(configuration.get("service_minutes", 0))
        resources = int(configuration.get("resources", 0))

        if arrival_rate < 0 or service_minutes <= 0 or resources < 1:
            raise ValueError(
                f"Invalid simulation configuration for department '{name}'."
            )

        configurations[name] = {
            "arrival_rate": arrival_rate,
            "service_minutes": service_minutes,
            "resources": resources,
        }

    return configurations


def _run_simulation(
    configurations: dict[str, dict],
    simulation_duration_hours: int,
) -> tuple[list[dict], int, int, float, float]:
    """Run a repeatable simulation using supplied configurations."""
    random.seed(42)
    env = simpy.Environment()
    simulations = {}

    for department, configuration in configurations.items():
        simulation = DepartmentSimulation(
            env,
            department,
            configuration,
        )
        simulations[department] = simulation

        # A department with no recorded historical activity has a zero
        # estimated arrival rate. Keep it in the response, but do not call
        # expovariate(0), which would fail.
        if configuration["arrival_rate"] > 0:
            env.process(patient_arrival_process(env, simulation))

    env.run(until=simulation_duration_hours)

    return _build_department_results(
        simulations,
        simulation_duration_hours,
    )


def run_digital_twin(baseline: dict) -> dict:
    """Simulate operations using the supplied hospital database baseline."""
    configurations = _baseline_configurations(baseline)

    (
        department_results,
        total_arrived,
        total_completed,
        average_wait,
        overall_utilization,
    ) = _run_simulation(configurations, SIMULATION_HOURS)

    return {
        "data_source": (
            "Hospital database operational records; patient flows and "
            "waiting times are simulation estimates"
        ),
        "simulation_engine": "SimPy discrete-event simulation",
        "simulation_assumptions": baseline.get("simulation_assumptions", {
            "service_minutes_per_patient": (
                next(iter(configurations.values()))["service_minutes"]
                if configurations else None
            ),
            "service_time_basis": "Configurable modelling assumption; not measured clinical data",
            "arrival_rate_basis": "Historical activity proxy supplied by the hospital baseline",
            "resource_basis": "Active staff count used as parallel simulation capacity",
        }),
        "summary": {
            "simulation_duration_hours": SIMULATION_HOURS,
            "total_patients_arrived": total_arrived,
            "total_patients_completed": total_completed,
            "average_wait_minutes": round(average_wait, 2),
            "overall_resource_utilization_percentage": round(
                overall_utilization,
                2,
            ),
        },
        "departments": department_results,
    }


def run_scenario(
    baseline: dict,
    demand_change_percentage: float = 0,
    doctor_change: int = 0,
    nurse_change: int = 0,
    simulation_duration_hours: int = 24,
) -> dict:
    """Run a scenario from the same baseline used by other comparisons."""
    if not -50 <= demand_change_percentage <= 100:
        raise ValueError("Demand change must be between -50% and 100%.")

    if simulation_duration_hours < 1:
        raise ValueError("Simulation duration must be at least one hour.")

    base_configurations = _baseline_configurations(baseline)

    workforce_plan = optimize_scenario_workforce(
        demand_change_percentage=demand_change_percentage,
        doctor_change=doctor_change,
        nurse_change=nurse_change,
        baseline=baseline,
    )

    demand_multiplier = 1 + demand_change_percentage / 100
    scenario_configurations = {}

    # Apply the staffing change as a hospital-wide change, distributed
    # proportionally across departments. The baseline itself is not mutated.
    baseline_departments = {
        item["department"]: item
        for item in baseline["departments"]
    }
    total_active_staff = sum(
        max(0, int(item.get("active_staff", 0)))
        for item in baseline["departments"]
    )
    total_staff_change = doctor_change + nurse_change

    for department, configuration in base_configurations.items():
        item = baseline_departments[department]
        updated = configuration.copy()
        updated["arrival_rate"] = (
            configuration["arrival_rate"] * demand_multiplier
        )

        if total_active_staff > 0:
            department_share = (
                max(0, int(item.get("active_staff", 0)))
                / total_active_staff
            )
            resource_delta = round(total_staff_change * department_share)
        else:
            resource_delta = 0

        updated["resources"] = max(
            1,
            configuration["resources"] + resource_delta,
        )

        total_beds = int(item.get("total_beds", 0))
        if total_beds > 0:
            updated["resources"] = min(
                updated["resources"],
                total_beds,
            )

        scenario_configurations[department] = updated

    (
        department_results,
        total_arrived,
        total_completed,
        average_wait,
        overall_utilization,
    ) = _run_simulation(
        scenario_configurations,
        simulation_duration_hours,
    )

    decision_analysis = _build_scenario_decision_analysis(
        departments=department_results,
        average_wait=average_wait,
        utilization=overall_utilization,
        workforce_plan=workforce_plan,
    )

    return {
        "data_source": (
            "Hospital database operational baseline; scenario results "
            "are simulated estimates"
        ),
        "simulation_engine": "SimPy discrete-event simulation",
        "simulation_assumptions": baseline.get("simulation_assumptions", {
            "service_minutes_per_patient": (
                next(iter(scenario_configurations.values()))["service_minutes"]
                if scenario_configurations else None
            ),
            "service_time_basis": "Configurable modelling assumption; not measured clinical data",
            "arrival_rate_basis": "Historical activity proxy supplied by the hospital baseline",
            "resource_basis": "Active staff count used as parallel simulation capacity",
        }),
        "scenario": {
            "demand_change_percentage": demand_change_percentage,
            "doctor_change": doctor_change,
            "nurse_change": nurse_change,
            "simulation_duration_hours": simulation_duration_hours,
        },
        "summary": {
            "simulation_duration_hours": simulation_duration_hours,
            "total_patients_arrived": total_arrived,
            "total_patients_completed": total_completed,
            "average_wait_minutes": round(average_wait, 2),
            "overall_resource_utilization_percentage": round(
                overall_utilization,
                2,
            ),
        },
        "results": [
            {
                "name": "Demand Change",
                "value": demand_change_percentage,
                "unit": "%",
            },
            {
                "name": "Doctor Change",
                "value": doctor_change,
                "unit": "staff",
            },
            {
                "name": "Nurse Change",
                "value": nurse_change,
                "unit": "staff",
            },
            {
                "name": "Patients Arrived",
                "value": total_arrived,
                "unit": "patients",
            },
            {
                "name": "Patients Completed",
                "value": total_completed,
                "unit": "patients",
            },
            {
                "name": "Average Waiting",
                "value": round(average_wait, 2),
                "unit": "minutes",
            },
            {
                "name": "Resource Utilization",
                "value": round(overall_utilization, 2),
                "unit": "%",
            },
        ],
        "departments": department_results,
        "decision_analysis": decision_analysis,
        "workforce_plan": workforce_plan,
    }


def _build_department_diagnoses(
    departments: list[dict],
    workforce_plan: dict,
) -> list[dict]:
    """
    Compare Digital Twin operational pressure with
    OR-Tools workforce optimization.

    This identifies whether a department is primarily:
    - a staffing constraint,
    - a capacity/patient-flow bottleneck,
    - a patient-flow bottleneck,
    - resource pressure,
    - or stable.
    """

    workforce_by_department = {}

    for allocation in workforce_plan.get(
        "allocations",
        [],
    ):
        department = allocation[
            "department"
        ]

        if department not in workforce_by_department:
            workforce_by_department[
                department
            ] = {
                "shortage": 0,
                "required": 0,
                "allocated": 0,
            }

        workforce_by_department[
            department
        ]["shortage"] += allocation[
            "shortage"
        ]

        workforce_by_department[
            department
        ]["required"] += allocation[
            "required_staff"
        ]

        workforce_by_department[
            department
        ]["allocated"] += allocation[
            "allocated_staff"
        ]

    diagnoses = []

    for department in departments:

        name = department[
            "department"
        ]

        wait = department[
            "average_wait_minutes"
        ]

        utilization = department[
            "resource_utilization_percentage"
        ]

        workforce = workforce_by_department.get(
            name,
            {
                "shortage": 0,
                "required": 0,
                "allocated": 0,
            },
        )

        shortage = workforce[
            "shortage"
        ]

        # -----------------------------------------------------
        # 1. Staffing constraint
        # -----------------------------------------------------

        if shortage > 0:

            diagnosis = (
                "Staffing Constraint"
            )

            severity = "High"

            explanation = (
                f"{name} has a workforce shortage "
                f"of {shortage} staff position"
                f"{'s' if shortage != 1 else ''}."
            )

            recommended_action = (
                "Increase staffing availability "
                "or redistribute qualified staff."
            )

        # -----------------------------------------------------
        # 2. Capacity / patient-flow bottleneck
        # -----------------------------------------------------

        elif (
            wait >= 15
            and utilization >= 90
        ):

            diagnosis = (
                "Capacity / Patient-Flow Bottleneck"
            )

            severity = "High"

            explanation = (
                f"{name} has high simulated waiting "
                f"time ({wait:.2f} minutes) and resource "
                f"utilization of {utilization:.2f}%, "
                "while the workforce optimizer reports "
                "no staffing shortage."
            )

            recommended_action = (
                "Investigate workflow bottlenecks, "
                "service capacity, queue management, "
                "and resource balancing before adding staff."
            )

        # -----------------------------------------------------
        # 3. Patient-flow bottleneck
        # -----------------------------------------------------

        elif wait >= 15:

            diagnosis = (
                "Patient-Flow Bottleneck"
            )

            severity = "Medium"

            explanation = (
                f"{name} has elevated simulated "
                f"waiting time of {wait:.2f} minutes "
                "despite having no workforce shortage."
            )

            recommended_action = (
                "Review queue management, treatment "
                "times, and patient routing."
            )

        # -----------------------------------------------------
        # 4. Resource pressure
        # -----------------------------------------------------

        elif utilization >= 80:

            diagnosis = (
                "Resource Pressure"
            )

            severity = "Medium"

            explanation = (
                f"{name} is operating at "
                f"{utilization:.2f}% simulated "
                "resource utilization."
            )

            recommended_action = (
                "Review resource utilization "
                "and consider capacity balancing."
            )

        # -----------------------------------------------------
        # 5. Stable
        # -----------------------------------------------------

        else:

            diagnosis = "Stable"

            severity = "Low"

            explanation = (
                f"{name} shows manageable simulated "
                "waiting time and resource utilization."
            )

            recommended_action = (
                "Continue monitoring department performance."
            )

        diagnoses.append(
            {
                "department": name,
                "diagnosis": diagnosis,
                "severity": severity,
                "staffing_shortage": shortage,
                "average_wait_minutes": round(
                    wait,
                    2,
                ),
                "resource_utilization_percentage": round(
                    utilization,
                    2,
                ),
                "explanation": explanation,
                "recommended_action": (
                    recommended_action
                ),
            }
        )

    severity_order = {
        "High": 0,
        "Medium": 1,
        "Low": 2,
    }

    diagnoses.sort(
        key=lambda item: (
            severity_order[
                item["severity"]
            ],
            -item[
                "average_wait_minutes"
            ],
        )
    )

    return diagnoses


def _build_scenario_decision_analysis(
    departments: list[dict],
    average_wait: float,
    utilization: float,
    workforce_plan: dict,
) -> dict:

    recommendations = []

    risk_score = 0.0

    # ---------------------------------------------------------
    # Risk score
    # ---------------------------------------------------------

    if average_wait >= 60:
        risk_score += 50
    elif average_wait >= 30:
        risk_score += 35
    elif average_wait >= 10:
        risk_score += 20
    elif average_wait >= 5:
        risk_score += 10

    if utilization >= 90:
        risk_score += 50
    elif utilization >= 75:
        risk_score += 35
    elif utilization >= 60:
        risk_score += 20
    elif utilization >= 50:
        risk_score += 10

    risk_score = min(
        risk_score,
        100,
    )

    # ---------------------------------------------------------
    # Risk level
    # ---------------------------------------------------------

    if risk_score >= 70:
        risk_level = "Critical"

    elif risk_score >= 40:
        risk_level = "High"

    elif risk_score >= 20:
        risk_level = "Medium"

    else:
        risk_level = "Low"

    # ---------------------------------------------------------
    # Root-cause diagnosis
    # ---------------------------------------------------------

    department_diagnoses = (
        _build_department_diagnoses(
            departments=departments,
            workforce_plan=workforce_plan,
        )
    )

    high_diagnoses = [
        item
        for item in department_diagnoses
        if item["severity"] == "High"
    ]

    staffing_diagnoses = [
        item
        for item in department_diagnoses
        if item["diagnosis"]
        == "Staffing Constraint"
    ]

    capacity_diagnoses = [
        item
        for item in department_diagnoses
        if item["diagnosis"]
        == "Capacity / Patient-Flow Bottleneck"
    ]

    # ---------------------------------------------------------
    # Find highest operational-risk department
    # ---------------------------------------------------------

    highest_risk_department = None

    if departments:
        highest_risk_department = max(
            departments,
            key=lambda item: (
                item[
                    "average_wait_minutes"
                ]
                + item[
                    "resource_utilization_percentage"
                ]
            ),
        )

    # ---------------------------------------------------------
    # Staffing recommendation
    # ---------------------------------------------------------

    if staffing_diagnoses:

        top_staffing = (
            staffing_diagnoses[0]
        )

        shortage = (
            top_staffing[
                "staffing_shortage"
            ]
        )

        recommendations.append(
            {
                "priority": "High",
                "title": (
                    "Resolve staffing constraint"
                ),
                "description": (
                    f"{top_staffing['department']} "
                    f"has a simulated workforce "
                    f"shortage of {shortage} staff "
                    f"position"
                    f"{'s' if shortage != 1 else ''}. "
                    "Redistribute or increase "
                    "qualified staff availability."
                ),
                "department": (
                    top_staffing[
                        "department"
                    ]
                ),
            }
        )

    # ---------------------------------------------------------
    # Capacity bottleneck recommendation
    # ---------------------------------------------------------

    if capacity_diagnoses:

        top_capacity = (
            capacity_diagnoses[0]
        )

        recommendations.append(
            {
                "priority": "High",
                "title": (
                    "Address capacity bottleneck"
                ),
                "description": (
                    f"{top_capacity['department']} "
                    f"shows "
                    f"{top_capacity['average_wait_minutes']:.2f} "
                    "minutes of simulated waiting and "
                    f"{top_capacity['resource_utilization_percentage']:.2f}% "
                    "resource utilization without a "
                    "corresponding workforce shortage. "
                    "Review patient flow and service capacity."
                ),
                "department": (
                    top_capacity[
                        "department"
                    ]
                ),
            }
        )

    # ---------------------------------------------------------
    # Department-specific waiting recommendation
    # ---------------------------------------------------------

    if highest_risk_department:

        department = (
            highest_risk_department[
                "department"
            ]
        )

        department_wait = (
            highest_risk_department[
                "average_wait_minutes"
            ]
        )

        department_utilization = (
            highest_risk_department[
                "resource_utilization_percentage"
            ]
        )

        if (
            department_wait >= 60
            and not any(
                item["department"] == department
                and item["title"]
                == "Reduce patient waiting time"
                for item in recommendations
            )
        ):

            recommendations.append(
                {
                    "priority": "High",
                    "title": (
                        "Reduce patient waiting time"
                    ),
                    "description": (
                        f"{department} has a simulated "
                        f"average waiting time of "
                        f"{department_wait:.2f} minutes. "
                        "Increase service capacity or "
                        "improve patient flow."
                    ),
                    "department": department,
                }
            )

        if (
            department_utilization >= 90
            and not any(
                item["department"] == department
                and item["title"]
                == "Increase resource capacity"
                for item in recommendations
            )
        ):

            recommendations.append(
                {
                    "priority": "High",
                    "title": (
                        "Increase resource capacity"
                    ),
                    "description": (
                        f"{department} reaches "
                        f"{department_utilization:.2f}% "
                        "simulated resource utilization. "
                        "Additional capacity should be "
                        "considered before demand increases."
                    ),
                    "department": department,
                }
            )

    # ---------------------------------------------------------
    # Overall capacity recommendation
    # ---------------------------------------------------------

    if utilization >= 75:

        recommendations.append(
            {
                "priority": "High",
                "title": (
                    "Prepare for capacity pressure"
                ),
                "description": (
                    f"Overall simulated resource "
                    f"utilization reaches "
                    f"{utilization:.2f}%. "
                    "Review workforce and resource "
                    "availability before the demand peak."
                ),
                "department": None,
            }
        )

    # ---------------------------------------------------------
    # Overall patient-flow recommendation
    # ---------------------------------------------------------

    if average_wait >= 30:

        recommendations.append(
            {
                "priority": "High",
                "title": (
                    "Prioritize patient-flow intervention"
                ),
                "description": (
                    f"Average simulated waiting time "
                    f"reaches {average_wait:.2f} minutes. "
                    "Consider queue reduction and "
                    "capacity-balancing measures."
                ),
                "department": None,
            }
        )

    # ---------------------------------------------------------
    # Fallback
    # ---------------------------------------------------------

    if not recommendations:

        recommendations.append(
            {
                "priority": "Low",
                "title": (
                    "Continue monitoring operations"
                ),
                "description": (
                    "The simulated scenario remains "
                    "within the defined operational "
                    "thresholds."
                ),
                "department": None,
            }
        )

    # ---------------------------------------------------------
    # Overall explanation
    # ---------------------------------------------------------

    if risk_level == "Critical":

        explanation = (
            "The scenario indicates severe operational "
            "pressure. Waiting time and/or resource "
            "utilization has reached a level that may "
            "require immediate capacity intervention."
        )

    elif risk_level == "High":

        explanation = (
            "The scenario indicates significant "
            "operational pressure. Hospital capacity "
            "should be reviewed before this situation "
            "occurs in practice."
        )

    elif risk_level == "Medium":

        explanation = (
            "The scenario indicates moderate operational "
            "pressure. Monitoring and preventive planning "
            "are recommended."
        )

    else:

        explanation = (
            "The scenario remains within the defined "
            "operational thresholds with no major "
            "capacity pressure detected."
        )

    if high_diagnoses:

        explanation += (
            f" {len(high_diagnoses)} department"
            f"{'s' if len(high_diagnoses) != 1 else ''} "
            "has been identified for high-priority "
            "intervention."
        )

    return {
        "risk_level": risk_level,
        "risk_score": round(
            risk_score,
            2,
        ),
        "explanation": explanation,
        "recommendations": recommendations,
        "department_diagnoses": (
            department_diagnoses
        ),
    }