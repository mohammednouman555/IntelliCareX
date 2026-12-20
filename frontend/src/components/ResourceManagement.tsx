import "./ResourceManagement.css";

import { useEffect, useMemo, useState } from "react";

import {
  medicalEquipmentApi,
  suppliesInventoryApi,
  pharmacyStockApi,
  hospitalApi,
} from "../services/api";

import type {
  ResourceApiInput,
  ResourceApiRecord,
} from "../services/api";

import type { User } from "../types/auth";
import type { Hospital } from "../types/hospital";

type ResourceKind = "equipment" | "supplies" | "pharmacy";

type ResourceRecord = {
  id: string;
  hospital_id: string;
  name: string;
  category: string;
  quantity: number;
  unit: string;
  location: string;
  status: string;
  notes: string;
  createdAt: string;
  updatedAt: string;
};

type ResourceDraft = Omit<
  ResourceRecord,
  "id" | "hospital_id" | "createdAt" | "updatedAt"
>;

const MODULES: Record<
  ResourceKind,
  {
    title: string;
    description: string;
    noun: string;
    categories: string[];
    statuses: string[];
    units: string[];
  }
> = {
  equipment: {
    title: "Medical Equipment",
    description:
      "Track equipment inventory, condition, location and maintenance.",
    noun: "Equipment",
    categories: [
      "Diagnostic",
      "Monitoring",
      "Life Support",
      "Surgical",
      "Other",
    ],
    statuses: [
      "Available",
      "In Use",
      "Maintenance",
      "Out of Service",
    ],
    units: ["Units"],
  },

  supplies: {
    title: "Supplies & Inventory",
    description:
      "Manage consumables, stock quantities and replenishment.",
    noun: "Supply",
    categories: [
      "PPE",
      "Consumables",
      "Cleaning",
      "Surgical Supplies",
      "Other",
    ],
    statuses: [
      "In Stock",
      "Low Stock",
      "Out of Stock",
    ],
    units: [
      "Units",
      "Boxes",
      "Packs",
      "Bottles",
      "Cases",
    ],
  },

  pharmacy: {
    title: "Pharmacy Stock",
    description:
      "Track medicine quantities, batches and expiry dates.",
    noun: "Medicine",
    categories: [
      "Tablet",
      "Capsule",
      "Syrup",
      "Injection",
      "Other",
    ],
    statuses: [
      "In Stock",
      "Low Stock",
      "Out of Stock",
    ],
    units: [
      "Units",
      "Strips",
      "Bottles",
      "Vials",
      "Boxes",
    ],
  },
};

const emptyDraft = (): ResourceDraft => ({
  name: "",
  category: "",
  quantity: 0,
  unit: "Units",
  location: "",
  status: "",
  notes: "",
});

function getResourceApi(kind: ResourceKind) {
  switch (kind) {
    case "equipment":
      return medicalEquipmentApi;

    case "supplies":
      return suppliesInventoryApi;

    case "pharmacy":
      return pharmacyStockApi;
  }
}

function mapResource(
  record: ResourceApiRecord,
): ResourceRecord {
  return {
    id: record.id,
    hospital_id: record.hospital_id,
    name: record.name,
    category: record.category,
    quantity: record.quantity,
    unit: record.unit,
    location: record.location,
    status: record.status,
    notes: record.notes ?? "",
    createdAt: record.created_at,
    updatedAt: record.updated_at,
  };
}

export default function ResourceManagement({
  kind,
  onBack,
  user,
}: {
  kind: ResourceKind;
  onBack: () => void;
  user: User;
}) {
  const config = MODULES[kind];
  const api = getResourceApi(kind);

  const isAdmin = user.role === "Admin";

  const [records, setRecords] = useState<ResourceRecord[]>([]);

  const [draft, setDraft] = useState<ResourceDraft>(emptyDraft);

  const [editingId, setEditingId] = useState<string | null>(null);

  const [search, setSearch] = useState("");

  const [formOpen, setFormOpen] = useState(false);

  const [error, setError] = useState("");

  const [success, setSuccess] = useState("");

  const [loading, setLoading] = useState(true);

  const [saving, setSaving] = useState(false);

  const [deletingId, setDeletingId] = useState<string | null>(null);

  const [hospitals, setHospitals] = useState<Hospital[]>([]);

  const [selectedHospitalId, setSelectedHospitalId] = useState("");

  const [hospitalsLoading, setHospitalsLoading] = useState(false);
  useEffect(() => {
    let active = true;

    async function loadRecords() {
      setLoading(true);
      setError("");
      setSuccess("");
      setRecords([]);

      try {
        const result = await api.list();

        if (active) {
          setRecords(result.map(mapResource));
        }
      } catch (err) {
        if (active) {
          setError(
            err instanceof Error
              ? err.message
              : `Unable to load ${config.title.toLowerCase()}.`,
          );
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    void loadRecords();

    return () => {
      active = false;
    };
  }, [api, config.title]);

  useEffect(() => {
    if (!isAdmin) {
      return;
    }

    let active = true;

    async function loadHospitals() {
      setHospitalsLoading(true);

      try {
        const result = await hospitalApi.list();

        if (active) {
          setHospitals(result);

          setSelectedHospitalId((current) => {
            if (
              current &&
              result.some((hospital) => hospital.id === current)
            ) {
              return current;
            }

            return result[0]?.id ?? "";
          });
        }
      } catch (err) {
        if (active) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to load hospitals.",
          );
        }
      } finally {
        if (active) {
          setHospitalsLoading(false);
        }
      }
    }

    void loadHospitals();

    return () => {
      active = false;
    };
  }, [isAdmin]);

  const filteredRecords = useMemo(() => {
    const term = search.trim().toLowerCase();

    if (!term) return records;

    return records.filter((record) =>
      [
        record.name,
        record.category,
        record.location,
        record.status,
        record.notes,
      ].some((value) =>
        value.toLowerCase().includes(term),
      ),
    );
  }, [records, search]);

  const totalQuantity = records.reduce(
    (sum, record) => sum + record.quantity,
    0,
  );

  const lowStockCount = records.filter(
    (record) => record.status === "Low Stock",
  ).length;

  const unavailableCount = records.filter((record) =>
    [
      "Out of Stock",
      "Out of Service",
      "Maintenance",
    ].includes(record.status),
  ).length;

  function startAdd() {
    setDraft({
      ...emptyDraft(),
      category: config.categories[0],
      status: config.statuses[0],
      unit: config.units[0],
    });

    setEditingId(null);
    setError("");
    setSuccess("");
    setFormOpen(true);
  }

  function startEdit(record: ResourceRecord) {
    setDraft({
      name: record.name,
      category: record.category,
      quantity: record.quantity,
      unit: record.unit,
      location: record.location,
      status: record.status,
      notes: record.notes,
    });

    setEditingId(record.id);
    setError("");
    setSuccess("");
    setFormOpen(true);
  }

  function updateDraft<K extends keyof ResourceDraft>(
    field: K,
    value: ResourceDraft[K],
  ) {
    setDraft((previous) => ({
      ...previous,
      [field]: value,
    }));
  }

  async function saveRecord(
    event: React.FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    setError("");
    setSuccess("");

    const name = draft.name.trim();
    const location = draft.location.trim();

    if (!name || !location) {
      setError("Name and location are required.");
      return;
    }

    if (
      !Number.isFinite(draft.quantity) ||
      draft.quantity < 0 ||
      !Number.isInteger(draft.quantity)
    ) {
      setError(
        "Quantity must be a non-negative whole number.",
      );
      return;
    }

    if (isAdmin && !editingId && !selectedHospitalId) {
      setError("Please select a hospital.");
      return;
    }

    const payload: ResourceApiInput = {
      name,
      category: draft.category,
      quantity: draft.quantity,
      unit: draft.unit,
      location,
      status: draft.status,
      notes: draft.notes.trim() || null,
      ...(isAdmin && !editingId
        ? { hospital_id: selectedHospitalId }
        : {}),
    };

    setSaving(true);

    try {
      if (editingId) {
        const updated = await api.update(
          editingId,
          payload,
        );

        const mapped = mapResource(updated);

        setRecords((current) =>
          current.map((record) =>
            record.id === editingId ? mapped : record,
          ),
        );

        setSuccess(
          `${config.noun} updated successfully.`,
        );
      } else {
        const created = await api.create(payload);

        setRecords((current) => [
          mapResource(created),
          ...current,
        ]);

        setSuccess(
          `${config.noun} added successfully.`,
        );
      }

      setFormOpen(false);
      setEditingId(null);
      setDraft(emptyDraft());
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : `Unable to save ${config.noun.toLowerCase()}.`,
      );
    } finally {
      setSaving(false);
    }
  }

  async function deleteRecord(record: ResourceRecord) {
    const confirmed = window.confirm(
      `Delete "${record.name}"? This action cannot be undone.`,
    );

    if (!confirmed) return;

    setDeletingId(record.id);
    setError("");
    setSuccess("");

    try {
      await api.delete(record.id);

      setRecords((current) =>
        current.filter((item) => item.id !== record.id),
      );

      setSuccess(`${record.name} deleted.`);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to delete the record.",
      );
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <section className="resource-manager">
      <div className="resource-manager-heading">
        <div>
          <p className="resource-eyebrow">
            INTELLICAREX MODULE
          </p>

          <h1>{config.title}</h1>

          <p>{config.description}</p>
        </div>

        <button
          className="resource-button secondary"
          type="button"
          onClick={onBack}
        >
          Back to Resources
        </button>
      </div>

      <div className="resource-metrics">
        <article className="resource-metric">
          <span>Total records</span>
          <strong>{records.length}</strong>
        </article>

        <article className="resource-metric">
          <span>Total quantity</span>
          <strong>{totalQuantity.toLocaleString()}</strong>
        </article>

        <article className="resource-metric">
          <span>Low-stock records</span>
          <strong>{lowStockCount}</strong>
        </article>

        <article className="resource-metric">
          <span>Unavailable / maintenance</span>
          <strong>{unavailableCount}</strong>
        </article>
      </div>

      {success && (
        <p className="resource-message success" role="status">
          {success}
        </p>
      )}

      {error && (
        <p className="resource-message error" role="alert">
          {error}
        </p>
      )}

      <div className="resource-toolbar">
        <input
          aria-label={`Search ${config.title}`}
          placeholder="Search name, category, location or status..."
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />

        <button
          className="resource-button primary"
          type="button"
          onClick={startAdd}
          disabled={loading || saving}
        >
          + Add {config.noun}
        </button>
      </div>

      {formOpen && (
        <form
          className="resource-form"
          onSubmit={saveRecord}
        >
          <h2>
            {editingId
              ? `Edit ${config.noun}`
              : `Add ${config.noun}`}
          </h2>

          <div className="resource-form-grid">
            {isAdmin && !editingId && (
              <label className="resource-full-width">
                Hospital *

                <select
                  required
                  value={selectedHospitalId}
                  onChange={(event) =>
                    setSelectedHospitalId(event.target.value)
                  }
                  disabled={hospitalsLoading}
                >
                  <option value="">
                    {hospitalsLoading
                      ? "Loading hospitals..."
                      : "Select hospital"}
                  </option>

                  {hospitals.map((hospital) => (
                    <option
                      key={hospital.id}
                      value={hospital.id}
                    >
                      {hospital.name} ({hospital.code})
                    </option>
                  ))}
                </select>
              </label>
            )}

            <label>
              Name *

              <input
                required
                maxLength={150}
                value={draft.name}
                onChange={(event) =>
                  updateDraft("name", event.target.value)
                }
                placeholder={`Enter ${config.noun.toLowerCase()} name`}
              />
            </label>

            <label>
              Category *

              <select
                required
                value={draft.category}
                onChange={(event) =>
                  updateDraft("category", event.target.value)
                }
              >
                {config.categories.map((category) => (
                  <option key={category} value={category}>
                    {category}
                  </option>
                ))}
              </select>
            </label>

            <label>
              Quantity *

              <input
                required
                type="number"
                min="0"
                step="1"
                value={draft.quantity}
                onChange={(event) =>
                  updateDraft(
                    "quantity",
                    event.target.value === ""
                      ? 0
                      : Number(event.target.value),
                  )
                }
              />
            </label>

            <label>
              Unit

              <select
                value={draft.unit}
                onChange={(event) =>
                  updateDraft("unit", event.target.value)
                }
              >
                {config.units.map((unit) => (
                  <option key={unit} value={unit}>
                    {unit}
                  </option>
                ))}
              </select>
            </label>

            <label>
              Location *

              <input
                required
                maxLength={150}
                value={draft.location}
                onChange={(event) =>
                  updateDraft("location", event.target.value)
                }
                placeholder="e.g. Ward 2 / Store Room A"
              />
            </label>

            <label>
              Status *

              <select
                required
                value={draft.status}
                onChange={(event) =>
                  updateDraft("status", event.target.value)
                }
              >
                {config.statuses.map((status) => (
                  <option key={status} value={status}>
                    {status}
                  </option>
                ))}
              </select>
            </label>

            {kind === "pharmacy" && (
              <p className="resource-form-hint">
                Include medicine strength, batch number and
                expiry details in Notes. This version does
                not yet validate individual batches or
                expiry dates.
              </p>
            )}

            <label className="resource-full-width">
              Notes

              <textarea
                rows={3}
                maxLength={1000}
                value={draft.notes}
                onChange={(event) =>
                  updateDraft("notes", event.target.value)
                }
                placeholder="Optional details, maintenance notes or reorder information"
              />
            </label>
          </div>

          {error && (
            <p
              className="resource-message error"
              role="alert"
            >
              {error}
            </p>
          )}

          <div className="resource-form-actions">
            <button
              className="resource-button primary"
              type="submit"
              disabled={
                saving ||
                (isAdmin &&
                  !editingId &&
                  (!selectedHospitalId || hospitalsLoading))
              }
            >
              {saving
                ? "Saving..."
                : editingId
                  ? "Save Changes"
                  : `Add ${config.noun}`}
            </button>

            <button
              className="resource-button secondary"
              type="button"
              disabled={saving}
              onClick={() => {
                setFormOpen(false);
                setEditingId(null);
                setError("");
                setDraft(emptyDraft());
              }}
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      <div className="resource-table-card">
        <div className="resource-table-heading">
          <h2>{config.title} Records</h2>
          <span>{filteredRecords.length} record(s)</span>
        </div>

        <div className="resource-table-scroll">
          <table className="resource-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Category</th>
                <th>Quantity</th>
                <th>Location</th>
                <th>Status</th>
                <th>Notes</th>
                <th>Actions</th>
              </tr>
            </thead>

            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={7} className="resource-empty">
                    Loading {config.title.toLowerCase()}...
                  </td>
                </tr>
              ) : (
                <>
                  {filteredRecords.map((record) => (
                    <tr key={record.id}>
                      <td>
                        <strong>{record.name}</strong>
                      </td>

                      <td>{record.category}</td>

                      <td>
                        {record.quantity} {record.unit}
                      </td>

                      <td>{record.location}</td>

                      <td>
                        <span
                          className={`resource-status ${
                            record.status
                              .toLowerCase()
                              .replaceAll(" ", "-")
                          }`}
                        >
                          {record.status}
                        </span>
                      </td>

                      <td>{record.notes || "—"}</td>

                      <td>
                        <div className="resource-row-actions">
                          <button
                            className="resource-button small secondary"
                            type="button"
                            disabled={
                              saving || deletingId !== null
                            }
                            onClick={() => startEdit(record)}
                          >
                            Edit
                          </button>

                          <button
                            className="resource-button small danger"
                            type="button"
                            disabled={
                              saving || deletingId !== null
                            }
                            onClick={() =>
                              void deleteRecord(record)
                            }
                          >
                            {deletingId === record.id
                              ? "Deleting..."
                              : "Delete"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}

                  {filteredRecords.length === 0 && (
                    <tr>
                      <td
                        colSpan={7}
                        className="resource-empty"
                      >
                        {records.length === 0
                          ? `No ${config.title.toLowerCase()} records yet. Select Add ${config.noun} to create the first record.`
                          : "No records match your search."}
                      </td>
                    </tr>
                  )}
                </>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <p className="resource-storage-note">
        Records are stored in the IntelliCareX backend
        database and shared according to hospital access
        permissions.
      </p>
    </section>
  );
}
