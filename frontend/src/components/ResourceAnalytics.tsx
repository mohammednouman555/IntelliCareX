import { useEffect, useMemo, useState } from "react";

import "./ResourceManagement.css";

import {
  bedApi,
  medicalEquipmentApi,
  suppliesInventoryApi,
  pharmacyStockApi,
} from "../services/api";

import type {
  ResourceApiRecord,
} from "../services/api";

import type {
  Bed,
  Department,
} from "../types/hospital";

type ResourceRecord = {
  id: string;
  name: string;
  category: string;
  quantity: number;
  unit: string;
  location: string;
  status: string;
  notes: string;
};

function mapResource(
  record: ResourceApiRecord,
): ResourceRecord {
  return {
    id: record.id,
    name: record.name,
    category: record.category,
    quantity: record.quantity,
    unit: record.unit,
    location: record.location,
    status: record.status,
    notes: record.notes ?? "",
  };
}

export default function ResourceAnalytics({
  onBack,
  beds: initialBeds = [],
  departments: initialDepartments = [],
}: {
  onBack: () => void;
  beds?: Bed[];
  departments?: Department[];
}) {
  const [equipment, setEquipment] =
    useState<ResourceRecord[]>([]);

  const [supplies, setSupplies] =
    useState<ResourceRecord[]>([]);

  const [pharmacy, setPharmacy] =
    useState<ResourceRecord[]>([]);

  const [beds, setBeds] = useState<Bed[]>(initialBeds);

  const departments = initialDepartments;

  const [resourceLoading, setResourceLoading] =
    useState(true);

  const [bedLoading, setBedLoading] =
    useState(true);

  const [resourceError, setResourceError] =
    useState("");

  const [bedError, setBedError] =
    useState("");

  useEffect(() => {
    let active = true;

    async function loadResources() {
      setResourceLoading(true);
      setResourceError("");

      try {
        const [
          equipmentResult,
          suppliesResult,
          pharmacyResult,
        ] = await Promise.all([
          medicalEquipmentApi.list(),
          suppliesInventoryApi.list(),
          pharmacyStockApi.list(),
        ]);

        if (!active) return;

        setEquipment(equipmentResult.map(mapResource));
        setSupplies(suppliesResult.map(mapResource));
        setPharmacy(pharmacyResult.map(mapResource));
      } catch (error) {
        if (!active) return;

        setResourceError(
          error instanceof Error
            ? error.message
            : "Could not load resource analytics.",
        );
      } finally {
        if (active) {
          setResourceLoading(false);
        }
      }
    }

    async function loadBeds() {
      setBedLoading(true);
      setBedError("");

      try {
        const result = await bedApi.list();

        if (active) {
          setBeds(result);
        }
      } catch (error) {
        if (active) {
          setBedError(
            error instanceof Error
              ? error.message
              : "Could not load bed analytics.",
          );
        }
      } finally {
        if (active) {
          setBedLoading(false);
        }
      }
    }

    void loadResources();
    void loadBeds();

    return () => {
      active = false;
    };
  }, []);

  const all = useMemo(
    () => [
      ...equipment,
      ...supplies,
      ...pharmacy,
    ],
    [equipment, supplies, pharmacy],
  );

  const low = all.filter((record) =>
    [
      "low stock",
      "out of stock",
    ].includes(record.status.toLowerCase()),
  );

  const maintenance = equipment.filter((record) =>
    [
      "maintenance",
      "out of service",
    ].includes(record.status.toLowerCase()),
  );

  const availableBeds = beds.filter(
    (bed) =>
      bed.status.toLowerCase() === "available",
  ).length;

  const occupiedBeds = beds.filter(
    (bed) =>
      bed.status.toLowerCase() === "occupied",
  ).length;

  const bedUtilization = beds.length
    ? Math.round(
        (occupiedBeds / beds.length) * 100,
      )
    : 0;

  const groups = [
    {
      title: "Medical Equipment",
      records: equipment,
    },
    {
      title: "Supplies & Inventory",
      records: supplies,
    },
    {
      title: "Pharmacy Stock",
      records: pharmacy,
    },
  ];

  const statusRows = [
    "Available",
    "In Use",
    "Maintenance",
    "Out of Service",
    "In Stock",
    "Low Stock",
    "Out of Stock",
  ].map((status) => ({
    status,
    count: all.filter(
      (record) =>
        record.status.toLowerCase() ===
        status.toLowerCase(),
    ).length,
  }));

  return (
    <section className="resource-manager">
      <div className="resource-manager-heading">
        <div>
          <p className="resource-eyebrow">
            INTELLICAREX INTELLIGENCE
          </p>

          <h1>Resource Analytics</h1>

          <p>
            Inventory levels, equipment availability and
            bed utilization in one view.
          </p>
        </div>

        <button
          className="resource-button secondary"
          type="button"
          onClick={onBack}
        >
          Back to Resources
        </button>
      </div>

      {resourceError && (
        <p
          className="resource-message error"
          role="alert"
        >
          Resource data could not be loaded: {resourceError}
        </p>
      )}

      {bedError && (
        <p
          className="resource-message error"
          role="alert"
        >
          Bed data could not be loaded: {bedError}
          Inventory analytics remain available.
        </p>
      )}

      <div className="resource-metrics">
        <article className="resource-metric">
          <span>Resource records</span>
          <strong>
            {resourceLoading ? "..." : all.length}
          </strong>
        </article>

        <article className="resource-metric">
          <span>Total inventory quantity</span>
          <strong>
            {resourceLoading
              ? "..."
              : all
                  .reduce(
                    (sum, record) =>
                      sum + record.quantity,
                    0,
                  )
                  .toLocaleString()}
          </strong>
        </article>

        <article className="resource-metric">
          <span>Low / out-of-stock records</span>
          <strong>
            {resourceLoading ? "..." : low.length}
          </strong>
        </article>

        <article className="resource-metric">
          <span>Equipment maintenance</span>
          <strong>
            {resourceLoading ? "..." : maintenance.length}
          </strong>
        </article>

        <article className="resource-metric">
          <span>Available beds</span>
          <strong>
            {bedLoading ? "..." : availableBeds}
          </strong>
        </article>

        <article className="resource-metric">
          <span>Bed occupancy</span>
          <strong>
            {bedLoading ? "..." : `${bedUtilization}%`}
          </strong>
        </article>
      </div>

      <div className="resource-table-card">
        <div className="resource-table-heading">
          <h2>Resource category summary</h2>

          <span>
            {resourceLoading
              ? "Loading database records..."
              : "Live from backend database"}
          </span>
        </div>

        <div className="resource-table-scroll">
          <table className="resource-table">
            <thead>
              <tr>
                <th>Module</th>
                <th>Records</th>
                <th>Total quantity</th>
                <th>Low stock</th>
                <th>Unavailable / maintenance</th>
              </tr>
            </thead>

            <tbody>
              {groups.map(({ title, records }) => (
                <tr key={title}>
                  <td>
                    <strong>{title}</strong>
                  </td>

                  <td>
                    {resourceLoading ? "..." : records.length}
                  </td>

                  <td>
                    {resourceLoading
                      ? "..."
                      : records
                          .reduce(
                            (sum, record) =>
                              sum + record.quantity,
                            0,
                          )
                          .toLocaleString()}
                  </td>

                  <td>
                    {resourceLoading
                      ? "..."
                      : records.filter((record) =>
                          [
                            "low stock",
                            "out of stock",
                          ].includes(
                            record.status.toLowerCase(),
                          ),
                        ).length}
                  </td>

                  <td>
                    {resourceLoading
                      ? "..."
                      : records.filter((record) =>
                          [
                            "maintenance",
                            "out of service",
                          ].includes(
                            record.status.toLowerCase(),
                          ),
                        ).length}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="resource-table-card">
        <div className="resource-table-heading">
          <h2>Stock and equipment status</h2>
          <span>Counts by status</span>
        </div>

        <div className="resource-table-scroll">
          <table className="resource-table">
            <thead>
              <tr>
                <th>Status</th>
                <th>Records</th>
              </tr>
            </thead>

            <tbody>
              {statusRows.map((record) => (
                <tr key={record.status}>
                  <td>{record.status}</td>

                  <td>
                    {resourceLoading
                      ? "..."
                      : record.count}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="resource-table-card">
        <div className="resource-table-heading">
          <h2>Beds &amp; wards</h2>

          <span>
            {bedLoading ? "Loading..." : `${beds.length} total beds`}
          </span>
        </div>

        <div className="resource-metrics">
          <article className="resource-metric">
            <span>Available</span>
            <strong>
              {bedLoading ? "..." : availableBeds}
            </strong>
          </article>

          <article className="resource-metric">
            <span>Occupied</span>
            <strong>
              {bedLoading ? "..." : occupiedBeds}
            </strong>
          </article>

          <article className="resource-metric">
            <span>Other statuses</span>
            <strong>
              {bedLoading
                ? "..."
                : beds.length -
                  availableBeds -
                  occupiedBeds}
            </strong>
          </article>

          <article className="resource-metric">
            <span>Departments</span>
            <strong>{departments.length}</strong>
          </article>
        </div>

        <div className="resource-table-scroll">
          <table className="resource-table">
            <thead>
              <tr>
                <th>Bed</th>
                <th>Ward</th>
                <th>Type</th>
                <th>Department</th>
                <th>Status</th>
              </tr>
            </thead>

            <tbody>
              {beds.map((bed) => (
                <tr key={bed.id}>
                  <td>
                    <strong>{bed.bed_code}</strong>
                  </td>

                  <td>{bed.ward}</td>

                  <td>{bed.bed_type}</td>

                  <td>
                    {departments.find(
                      (department) =>
                        department.id === bed.department_id,
                    )?.name ?? "—"}
                  </td>

                  <td>{bed.status}</td>
                </tr>
              ))}

              {!bedLoading && beds.length === 0 && (
                <tr>
                  <td
                    colSpan={5}
                    className="resource-empty"
                  >
                    No bed records found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <p className="resource-storage-note">
        Inventory figures are calculated from the
        IntelliCareX backend database. Bed figures are
        loaded through the existing Bed API. This page
        reports current counts; it does not yet forecast
        future demand.
      </p>
    </section>
  );
}