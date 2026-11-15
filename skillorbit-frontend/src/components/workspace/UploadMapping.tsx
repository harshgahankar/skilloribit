import type { CandidateRecord, ColumnMapping, UploadPreview } from "../../api/workspace";

const FIELDS: [keyof CandidateRecord, string][] = [
  ["name", "Candidate name"], ["skills", "Skills"], ["id", "Candidate ID"],
  ["role", "Role"], ["company", "Company"], ["location", "Location"], ["years_experience", "Years of experience"],
  ["summary", "Profile summary"], ["open_to_work", "Open to work"], ["github_activity", "GitHub activity (0–100)"],
  ["response_time_hours", "Response time (hours)"],
];

export default function UploadMapping({ preview, mapping, busy, onChange, onCancel, onImport, replacing }: {
  preview: UploadPreview;
  mapping: ColumnMapping;
  busy: boolean;
  onChange: (mapping: ColumnMapping) => void;
  onCancel: () => void;
  onImport: () => void;
  replacing: boolean;
}) {
  const selected = Object.values(mapping);
  const duplicate = new Set(selected).size !== selected.length;
  return (
    <div className="mt-5 space-y-4 border-t border-slate-200 pt-5">
      <div>
        <h3 className="font-semibold">Preview and map columns</h3>
        <p className="text-sm text-slate-600">
          Showing {preview.rows.length} of {preview.row_count.toLocaleString()} rows. Only mapped columns are saved.
        </p>
      </div>
      <div className="overflow-x-auto rounded-lg border border-slate-200" tabIndex={0} aria-label="Source file preview" role="region">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50">
            <tr>{preview.columns.map((column) => <th key={column} scope="col" className="min-w-36 px-3 py-2">{column}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {preview.rows.map((row, index) => (
              <tr key={index}>
                {row.map((value, col) => <td key={preview.columns[col]} className="max-w-64 break-words px-3 py-2">{value || "—"}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {FIELDS.map(([field, label]) => (
          <div key={field} className="min-w-0 text-sm font-medium">
            <label htmlFor={`map-${field}`}>{label}{field === "name" ? " (required)" : ""}</label>
            <select id={`map-${field}`} className="mt-1 w-full rounded-lg border border-slate-300 bg-white p-2" disabled={busy}
              value={mapping[field] ?? ""}
              onChange={(event) => {
                const next = { ...mapping };
                if (event.target.value) next[field] = event.target.value;
                else delete next[field];
                onChange(next);
              }}>
              <option value="">Skip column</option>
              {preview.columns.map((column) => <option key={column} value={column}>{column}</option>)}
            </select>
          </div>
        ))}
      </div>
      {duplicate && <p role="alert" className="text-sm text-red-700">Use a different source column for each field.</p>}
      <div className="flex gap-3">
        <button type="button" disabled={busy || duplicate || !mapping.name}
          className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50" onClick={onImport}>
          {replacing ? "Replace dataset" : "Import dataset"}
        </button>
        <button type="button" disabled={busy} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold" onClick={onCancel}>
          Cancel preview
        </button>
      </div>
    </div>
  );
}
