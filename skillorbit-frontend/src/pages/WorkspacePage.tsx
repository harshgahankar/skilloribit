import { useContext, useEffect, useRef, useState } from "react";
import { Download, FileUp } from "lucide-react";
import { ApiError } from "../api/client";
import { deleteDataset, loadDataset, previewDataset, rankDataset, setRetention, uploadDataset } from "../api/workspace";
import type { Account, ColumnMapping, Dataset, Ranking, UploadPreview } from "../api/workspace";
import { accountContext } from "../components/workspace/accountContext";
import UploadMapping from "../components/workspace/UploadMapping";
import AppLayout from "../components/layout/AppLayout";

const PAGE_SIZE = 20;
const PANEL = "rounded-xl border border-outline-variant bg-white p-5 shadow-sm sm:p-6";
const PRIMARY = "rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-secondary disabled:opacity-50";
const SECONDARY = "rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold hover:bg-slate-50 disabled:opacity-50";
const INPUT = "w-full rounded-lg border border-slate-300 p-2.5 text-sm";
const TEMPLATE = "id,name,role,company,location,years_experience,skills\r\n1,Jordan Lee,Data Engineer,Example Co,Remote,4,Python;SQL;Airflow\r\n";

function downloadCsv(filename: string, text: string) {
  const url = URL.createObjectURL(new Blob(["\uFEFF", text], { type: "text/csv;charset=utf-8;" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function csvCell(value: string | number | null | undefined) {
  const text = String(value ?? "");
  const safe = /^[\s]*[=+@-]|^[\t\r\n]/.test(text) ? "'" + text : text;
  return '"' + safe.replaceAll('"', '""') + '"';
}

function Breakdown({ title, entries, total }: { title: string; entries: Dataset["top_skills"]; total: number }) {
  return (
    <section className={PANEL}>
      <h2 className="text-lg font-semibold">{title}</h2>
      {entries.length === 0 && <p className="mt-3 text-sm text-slate-600">No values supplied.</p>}
      <ul className="mt-3 space-y-3">
        {entries.map(([label, count]) => (
          <li key={label}>
            <div className="mb-1 flex justify-between gap-4 text-sm">
              <span className="break-all">{label}</span><span>{count}</span>
            </div>
            <div className="h-1.5 rounded-full bg-indigo-50" aria-hidden="true">
              <div className="h-full rounded-full bg-indigo-600" style={{ width: `${count / total * 100}%` }} />
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function WorkspacePage() {
  const context = useContext(accountContext);
  return context ? <Workspace {...context} /> : null;
}

function Workspace({ account, onAccountChange }: { account: Account; onAccountChange: (account: Account | null) => void }) {
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [ranking, setRanking] = useState<Ranking | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<UploadPreview | null>(null);
  const [mapping, setMapping] = useState<ColumnMapping>({});
  const [jobDescription, setJobDescription] = useState("");
  const [skills, setSkills] = useState("");
  const [preferredSkills, setPreferredSkills] = useState("");
  const [onlyQualified, setOnlyQualified] = useState(false);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [busy, setBusy] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    loadDataset()
      .then((result) => { if (active) setDataset(result); })
      .catch((cause) => {
        if (active && !(cause instanceof ApiError && cause.status === 401)) {
          setError("Could not load your workspace. Check the API connection.");
        }
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!dataset) return;
    const interval = window.setInterval(() => {
      if (Date.parse(dataset.expires_at) <= Date.now()) updateDataset(null);
    }, 10_000);
    return () => window.clearInterval(interval);
  }, [dataset]);

  async function run(label: string, action: () => Promise<void>) {
    setBusy(label);
    setError("");
    try {
      await action();
    } catch (cause) {
      if (!(cause instanceof ApiError && cause.status === 401)) {
        setError(cause instanceof Error ? cause.message : "The request failed. Please try again.");
      }
    } finally {
      setBusy("");
    }
  }

  function updateDataset(result: Dataset | null) {
    setDataset(result);
    setRanking(null);
    setSearch("");
    setPage(0);
    setOnlyQualified(false);
  }

  const candidates = dataset?.candidates ?? [];
  const byId = new Map(candidates.map((candidate) => [candidate.id, candidate]));
  const rankById = new Map(ranking?.results.map((result) => [result.id, result]));
  const ordered = ranking ? ranking.results.flatMap(({ id }) => {
    const candidate = byId.get(id);
    return candidate ? [candidate] : [];
  }) : candidates;
  const query = search.trim().toLowerCase();
  const filtered = ordered.filter((candidate) =>
    (!onlyQualified || rankById.get(candidate.id)?.missing_required_skills.length === 0) &&
    [candidate.name, candidate.role, candidate.company, candidate.location, ...candidate.skills,
      ...(rankById.get(candidate.id)?.matched_skills ?? [])]
      .some((value) => value.toLowerCase().includes(query)),
  );
  const maxPage = Math.max(Math.ceil(filtered.length / PAGE_SIZE) - 1, 0);
  const visible = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  function exportResults() {
    const rows = [
      ["id", "name", "role", "company", "location", "years_experience", "skills", "skill_coverage_pct", "matched_skills", "missing_must_have_skills"],
      ...filtered.map((candidate) => [
        candidate.id, candidate.name, candidate.role, candidate.company, candidate.location,
        candidate.years_experience, candidate.skills.join("; "), rankById.get(candidate.id)?.score,
        rankById.get(candidate.id)?.matched_skills.join("; "),
        rankById.get(candidate.id)?.missing_required_skills.join("; "),
      ]),
    ];
    downloadCsv("skillorbit-candidates.csv", rows.map((row) => row.map(csvCell).join(",")).join("\r\n"));
  }

  return (
    <AppLayout title="Candidate Workspace" actionLabel="Upload Dataset"
      onAction={() => { document.getElementById("upload-heading")?.scrollIntoView(); fileInput.current?.focus({ preventScroll: true }); }}>
      <div className="mx-auto max-w-[1600px] space-y-lg">
        <div id="workspace-overview" className="scroll-mt-20">
          <h1 className="font-geist text-3xl font-semibold tracking-tight sm:text-4xl">Candidate workspace</h1>
          <p className="mt-2 text-slate-600">Upload candidate data, explore the talent pool, and compare candidates against a job’s required skills.</p>
        </div>

        {error && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</p>}
        <div aria-live="polite" className="sr-only">
          {busy || (loading ? "Loading workspace" : dataset ? `${candidates.length} candidates loaded` : "No dataset loaded")}
        </div>

        <section className={PANEL} aria-labelledby="upload-heading">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 id="upload-heading" className="scroll-mt-20 text-lg font-semibold">Candidate dataset</h2>
              <p id="upload-help" className="mt-1 text-sm text-slate-600">CSV, XLSX, JSON, or JSONL. Up to 5 MB and 2,000 candidates.</p>
              <p className="mt-1 text-sm text-slate-600">Preview your file and map its columns before importing.</p>
            </div>
            <button type="button" className={SECONDARY} onClick={() => downloadCsv("skillorbit-template.csv", TEMPLATE)}>Download CSV template</button>
          </div>
          <form className="mt-4 flex flex-wrap items-center gap-3" onSubmit={(event) => {
            event.preventDefault();
            if (file) {
              void run("Reading preview", async () => {
                const result = await previewDataset(file);
                setPreview(result);
                setMapping(result.mapping);
              });
            }
          }}>
            <label htmlFor="dataset-file" className="sr-only">Candidate dataset file</label>
            <input ref={fileInput} id="dataset-file" type="file" accept=".csv,.xlsx,.json,.jsonl" aria-describedby="upload-help"
              disabled={!!busy || loading} onChange={(event) => {
                setFile(event.target.files?.[0] ?? null);
                setPreview(null);
                setError("");
              }}
              className="max-w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:px-3 file:py-2 file:font-medium file:text-indigo-800" />
            <button className={`${PRIMARY} inline-flex items-center gap-2`} disabled={!file || !!busy || loading}>
              <FileUp size={16} aria-hidden="true" />{busy === "Reading preview" ? "Reading preview…" : "Preview file"}
            </button>
          </form>
          {preview && file && (
            <UploadMapping preview={preview} mapping={mapping} busy={!!busy} replacing={!!dataset}
              onChange={setMapping} onCancel={() => setPreview(null)}
              onImport={() => void run("Importing dataset", async () => {
                updateDataset(await uploadDataset(file, mapping));
                setPreview(null);
                setFile(null);
                if (fileInput.current) fileInput.current.value = "";
              })} />
          )}
          {loading && <p className="mt-4 text-sm text-slate-600">Loading workspace…</p>}
          {dataset && (
            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-4">
              <p className="min-w-0 break-all text-sm"><strong>{dataset.filename}</strong> · {candidates.length.toLocaleString()} candidates</p>
              <button type="button" className="text-sm font-semibold text-red-700 hover:underline disabled:opacity-50" disabled={!!busy}
                onClick={() => {
                  if (window.confirm("Remove this dataset from the workspace?")) {
                    void run("Removing dataset", async () => { await deleteDataset(); updateDataset(null); });
                  }
                }}>Remove dataset</button>
            </div>
          )}
        </section>

        <section className={PANEL} aria-labelledby="retention-heading">
          <h2 id="retention-heading" className="scroll-mt-20 text-lg font-semibold">Data retention</h2>
          <p className="mt-1 text-sm text-slate-600">
            Datasets are automatically deleted after this many days from import.
            Shortening the period can delete an older dataset immediately.
          </p>
          <label className="mt-3 inline-flex items-center gap-3 text-sm font-medium">
            Keep uploads for
            <select className="rounded-lg border border-slate-300 bg-white p-2" value={account.retention_days} disabled={!!busy || loading}
              onChange={(event) => {
                const days = Number(event.target.value) as Account["retention_days"];
                if (days < account.retention_days && dataset) {
                  const imported = Date.parse(dataset.expires_at) - account.retention_days * 86_400_000;
                  if (imported + days * 86_400_000 <= Date.now() && !window.confirm("This retention period will delete the current dataset. Continue?")) return;
                }
                void run("Saving retention", async () => {
                  onAccountChange(await setRetention(days));
                  updateDataset(await loadDataset());
                });
              }}>
              <option value={7}>7 days</option>
              <option value={30}>30 days</option>
              <option value={90}>90 days</option>
            </select>
          </label>
          {dataset && <p className="mt-2 text-sm text-slate-600">Current dataset expires {new Date(dataset.expires_at).toLocaleString()}.</p>}
        </section>

        {dataset && (
          <>
            <div className="grid gap-6 md:grid-cols-2">
              <Breakdown title="Most common skills" entries={dataset.top_skills} total={candidates.length} />
              <Breakdown title="Most common roles" entries={dataset.top_roles} total={candidates.length} />
            </div>

            <section className={PANEL} aria-labelledby="ranking-heading">
              <h2 id="ranking-heading" className="scroll-mt-20 text-lg font-semibold">Rank by job skills</h2>
              <p className="mt-1 text-sm text-slate-600">Candidates who list all must-have skills rank first. Common aliases such as JS and JavaScript count as one skill.</p>
              <form className="mt-4 space-y-3" onSubmit={(event) => {
                event.preventDefault();
                void run("Ranking candidates", async () => {
                  setRanking(await rankDataset(dataset.revision, jobDescription, skills, preferredSkills));
                  setOnlyQualified(false);
                  setPage(0);
                });
              }}>
                <div className="grid gap-4 md:grid-cols-2">
                  <label className="space-y-1 text-sm font-medium">
                    <span>Must-have skills</span>
                    <input className={INPUT} placeholder="JavaScript, SQL" value={skills} maxLength={4000} onChange={(event) => setSkills(event.target.value)} />
                  </label>
                  <label className="space-y-1 text-sm font-medium">
                    <span>Preferred skills</span>
                    <input className={INPUT} placeholder="React, PostgreSQL" value={preferredSkills} maxLength={4000} onChange={(event) => setPreferredSkills(event.target.value)} />
                  </label>
                  <div className="space-y-1 text-sm md:col-span-2">
                    <label htmlFor="workspace-job-description" className="font-medium">Job description</label>
                    <textarea id="workspace-job-description" aria-describedby="job-description-help" className={INPUT} rows={3}
                      placeholder="Paste a job description" value={jobDescription} maxLength={15000} onChange={(event) => setJobDescription(event.target.value)} />
                    <p id="job-description-help" className="text-slate-600">Leave preferred skills blank to detect them from the description using skills in your dataset.</p>
                  </div>
                </div>
                <div className="flex gap-3">
                  <button className={PRIMARY} disabled={!!busy || (!skills.trim() && !preferredSkills.trim() && !jobDescription.trim())}>
                    {busy === "Ranking candidates" ? "Ranking…" : "Rank candidates"}
                  </button>
                  {ranking && <button type="button" className={SECONDARY} disabled={!!busy} onClick={() => { setRanking(null); setOnlyQualified(false); setPage(0); }}>Clear ranking</button>}
                </div>
              </form>
              {ranking && <p className="mt-4 break-words text-sm text-slate-700"><strong>Skills used in current ranking</strong> · {ranking.criteria.join(", ")}</p>}
              {!!ranking?.required_skills.length && <p className="mt-1 text-sm text-slate-700"><strong>Must-haves</strong> · {ranking.required_skills.join(", ")}</p>}
            </section>

            <section className={PANEL} aria-labelledby="results-heading">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <h2 id="results-heading" className="scroll-mt-20 text-lg font-semibold">{ranking ? "Ranked candidates" : "Candidates"}</h2>
                  <p className="text-sm text-slate-600">{filtered.length.toLocaleString()} of {candidates.length.toLocaleString()} candidates</p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {!!ranking?.required_skills.length && (
                    <label className="mr-2 flex items-center gap-2 text-sm">
                      <input type="checkbox" checked={onlyQualified} onChange={(event) => { setOnlyQualified(event.target.checked); setPage(0); }} />
                      Meets all must-haves
                    </label>
                  )}
                  <label className="sr-only" htmlFor="candidate-search">Search candidates</label>
                  <input id="candidate-search" type="search" className={`${INPUT} !w-auto`} placeholder="Search candidates" value={search}
                    onChange={(event) => { setSearch(event.target.value); setPage(0); }} />
                  <button type="button" className={`${SECONDARY} inline-flex items-center gap-2`} disabled={!filtered.length} onClick={exportResults}>
                    <Download size={16} aria-hidden="true" /> Export CSV
                  </button>
                </div>
              </div>
              <div className="mt-4 overflow-x-auto">
                <table className="w-full min-w-[700px] text-left text-sm">
                  <thead className="border-y border-slate-200 bg-slate-50 text-slate-700">
                    <tr>{["Candidate", "Role and company", "Location", "Experience", "Skills", ...(ranking ? ["Skill coverage"] : [])].map((header) => (
                      <th key={header} scope="col" className="px-3 py-2.5 font-semibold">{header}</th>
                    ))}</tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {visible.map((candidate) => {
                      const result = rankById.get(candidate.id);
                      return (
                        <tr key={candidate.id} className="align-top">
                          <th scope="row" className="px-3 py-3 font-semibold">{candidate.name}</th>
                          <td className="px-3 py-3">{[candidate.role, candidate.company].filter(Boolean).join(" · ") || "—"}</td>
                          <td className="px-3 py-3">{candidate.location || "—"}</td>
                          <td className="whitespace-nowrap px-3 py-3">{candidate.years_experience === null ? "—" : `${candidate.years_experience} yrs`}</td>
                          <td className="max-w-xs break-words px-3 py-3">
                            {candidate.skills.length > 5 ? <details><summary className="cursor-pointer text-indigo-800">{candidate.skills.slice(0, 5).join(", ")} · +{candidate.skills.length - 5}</summary><p className="mt-1">{candidate.skills.slice(5).join(", ")}</p></details> : candidate.skills.join(", ") || "—"}
                          </td>
                          {result && (
                            <td className="max-w-xs break-words px-3 py-3">
                              <strong className="text-indigo-800">{result.score}%</strong>
                              <p className="mt-0.5 text-slate-600">{result.matched_skills.join(", ") || "No listed matches"}</p>
                              {result.missing_required_skills.length > 0 && (
                                <p className="mt-1 font-medium text-amber-800">Missing must-haves · {result.missing_required_skills.join(", ")}</p>
                              )}
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
                {!visible.length && <p className="py-5 text-sm text-slate-600">No candidates match your search.</p>}
              </div>
              {maxPage > 0 && (
                <div className="mt-4 flex items-center justify-end gap-3 text-sm">
                  <button type="button" className={SECONDARY} disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
                  <span>Page {page + 1} of {maxPage + 1}</span>
                  <button type="button" className={SECONDARY} disabled={page >= maxPage} onClick={() => setPage(page + 1)}>Next</button>
                </div>
              )}
            </section>
          </>
        )}
      </div>
    </AppLayout>
  );
}
