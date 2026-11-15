export type DepartmentAnalytics = {
  department_id: string;
  department_name: string;
  department_code: string;

  capacity: number;
  total_beds: number;
  occupied_beds: number;
  available_beds: number;

  utilization_percentage: number;
};

export type StaffDistribution = {
  role: string;
  count: number;
};

export type AnalyticsOverview = {
  total_patients: number;

  total_appointments: number;
  scheduled_appointments: number;
  completed_appointments: number;
  cancelled_appointments: number;

  total_admissions: number;
  active_admissions: number;
  discharged_admissions: number;

  total_beds: number;
  available_beds: number;
  occupied_beds: number;
  overall_bed_utilization_percentage: number;

  departments: DepartmentAnalytics[];
  staff_distribution: StaffDistribution[];
};