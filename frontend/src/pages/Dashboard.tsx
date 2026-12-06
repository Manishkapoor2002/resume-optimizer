import * as React from "react";
import { ArrowRight, FolderPlus, Layers, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { ApiClientError, apiClient } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { Project } from "@/types/api";

export function Dashboard() {
  const [projects, setProjects] = React.useState<Project[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<ApiClientError | null>(null);

  const [createOpen, setCreateOpen] = React.useState(false);
  const [title, setTitle] = React.useState("");
  const [targetRole, setTargetRole] = React.useState("");
  const [targetSeniority, setTargetSeniority] = React.useState("");
  const [creating, setCreating] = React.useState(false);

  const [deleteTarget, setDeleteTarget] = React.useState<Project | null>(null);
  const [deleting, setDeleting] = React.useState(false);

  const loadProjects = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.listProjects();
      setProjects(data.projects);
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err
          : new ApiClientError(
              { code: "UNKNOWN", message: "Failed to load projects.", retryable: true, details: {} },
              0
            )
      );
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    void loadProjects();
  }, [loadProjects]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    setCreating(true);
    setError(null);
    try {
      const created = await apiClient.createProject({
        title: title.trim(),
        target_role: targetRole.trim() || null,
        target_seniority: targetSeniority.trim() || null,
      });
      setProjects((prev) => [created, ...prev]);
      setTitle("");
      setTargetRole("");
      setTargetSeniority("");
      setCreateOpen(false);
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err
          : new ApiClientError(
              { code: "CREATE_FAILED", message: "Failed to create project.", retryable: true, details: {} },
              0
            )
      );
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    setError(null);
    try {
      await apiClient.deleteProject(deleteTarget.id);
      setProjects((prev) => prev.filter((item) => item.id !== deleteTarget.id));
      setDeleteTarget(null);
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err
          : new ApiClientError(
              { code: "DELETE_FAILED", message: "Failed to delete project.", retryable: true, details: {} },
              0
            )
      );
    } finally {
      setDeleting(false);
    }
  };

  const rewrittenCount = React.useMemo(
    () =>
      projects.filter((p) =>
        ["rewritten", "exported", "evaluated"].includes(p.current_stage)
      ).length,
    [projects]
  );
  const evaluatedCount = React.useMemo(
    () => projects.filter((p) => p.current_stage === "evaluated").length,
    [projects]
  );

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-2">
          <p className="glass-subtle inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium text-primary">
            <Layers className="h-3.5 w-3.5" />
            Workspace Library
          </p>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-foreground md:text-4xl">
            Resume Projects
          </h1>
          <p className="max-w-[60ch] text-sm leading-relaxed text-muted-foreground">
            Manage isolated resume workspaces, inspect critic scores, and generate print-verified
            PDF exports.
          </p>
        </div>
        <Button onClick={() => setCreateOpen(true)}>
          <FolderPlus className="h-4 w-4" />
          New Project
        </Button>
      </div>

      {/* Apple Control-Center Translucent Summary Strip */}
      {!loading && projects.length > 0 ? (
        <div className="glass-surface grid grid-cols-1 divide-y divide-border/60 rounded-3xl sm:grid-cols-3 sm:divide-x sm:divide-y-0 motion-safe:animate-fade-up">
          <div className="p-5 sm:px-6">
            <p className="text-xs font-medium text-muted-foreground">Active Workspaces</p>
            <p className="mt-1 font-mono text-2xl font-semibold tabular-nums text-foreground">
              {projects.length}
            </p>
          </div>
          <div className="p-5 sm:px-6">
            <p className="text-xs font-medium text-muted-foreground">Rewritten or Exported</p>
            <p className="mt-1 font-mono text-2xl font-semibold tabular-nums text-foreground">
              {rewrittenCount}
            </p>
          </div>
          <div className="p-5 sm:px-6">
            <p className="text-xs font-medium text-muted-foreground">Final PDFs Evaluated</p>
            <p className="mt-1 font-mono text-2xl font-semibold tabular-nums text-foreground">
              {evaluatedCount}
            </p>
          </div>
        </div>
      ) : null}

      {error ? (
        <ErrorBanner
          code={error.code}
          message={error.message}
          retryable={error.retryable}
          onRetry={loadProjects}
          onDismiss={() => setError(null)}
        />
      ) : null}

      {loading ? (
        <LoadingSpinner label="Loading projects..." />
      ) : projects.length === 0 ? (
        <div className="glass-surface rounded-3xl p-8 motion-safe:animate-fade-up">
          <h2 className="font-display text-xl font-semibold text-foreground">
            No resume projects yet
          </h2>
          <p className="mt-2 max-w-[55ch] text-sm leading-relaxed text-muted-foreground">
            Start a workspace to upload a PDF, DOCX, TXT, or Markdown resume and walk through
            structural analysis, rubric scoring, evidence-grounded rewriting, and PDF export.
          </p>
          <Button className="mt-5" onClick={() => setCreateOpen(true)}>
            <FolderPlus className="h-4 w-4" />
            Create First Project
          </Button>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
          {projects.map((project, index) => (
            <Card
              key={project.id}
              interactive
              style={{ animationDelay: `${Math.min(index * 60, 360)}ms` }}
              className="group flex flex-col justify-between motion-safe:animate-fade-up"
            >
              <CardHeader>
                <div className="flex items-start justify-between gap-2">
                  <CardTitle className="line-clamp-1 font-display text-lg">
                    {project.title}
                  </CardTitle>
                  <Badge variant="secondary" className="shrink-0 font-mono text-[11px] capitalize">
                    {project.current_stage.replace("_", " ")}
                  </Badge>
                </div>
                <CardDescription>
                  {project.target_role ? `Target: ${project.target_role}` : "General optimization"}
                  {project.target_seniority ? ` (${project.target_seniority})` : ""}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <p className="font-mono text-[11px] text-muted-foreground tabular-nums">
                  Updated {formatDate(project.updated_at)}
                </p>
                <div className="flex items-center justify-between gap-2 border-t border-border/50 pt-3.5">
                  <Link
                    to={`/projects/${project.id}`}
                    className="inline-flex items-center gap-1.5 rounded-full py-1 text-sm font-medium text-primary transition-colors hover:underline"
                  >
                    Open Workspace
                    <ArrowRight className="h-3.5 w-3.5 transition-transform duration-200 ease-apple-spring group-hover:translate-x-1" />
                  </Link>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Delete ${project.title}`}
                    onClick={() => setDeleteTarget(project)}
                  >
                    <Trash2 className="h-4 w-4 text-destructive" />
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <Dialog
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Create Resume Project"
        description="Set a workspace title and optional target role before uploading your resume."
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="flex flex-col gap-2">
            <label htmlFor="project-title" className="text-sm font-medium text-foreground">
              Project Title
            </label>
            <Input
              id="project-title"
              required
              placeholder="e.g., 2026 Backend Engineer Resume"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
          <div className="flex flex-col gap-2">
            <label htmlFor="target-role" className="text-sm font-medium text-foreground">
              Target Role (Optional)
            </label>
            <Input
              id="target-role"
              placeholder="e.g., Senior Platform Engineer"
              value={targetRole}
              onChange={(e) => setTargetRole(e.target.value)}
            />
          </div>
          <div className="flex flex-col gap-2">
            <label htmlFor="target-seniority" className="text-sm font-medium text-foreground">
              Target Seniority (Optional)
            </label>
            <Input
              id="target-seniority"
              placeholder="e.g., Senior, Staff, Mid-level"
              value={targetSeniority}
              onChange={(e) => setTargetSeniority(e.target.value)}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setCreateOpen(false)} disabled={creating}>
              Cancel
            </Button>
            <Button type="submit" disabled={creating || !title.trim()}>
              {creating ? "Creating..." : "Create Project"}
            </Button>
          </div>
        </form>
      </Dialog>

      <Dialog
        open={deleteTarget !== null}
        onClose={() => setDeleteTarget(null)}
        title="Delete Project"
        description="This permanently removes the project, all versions, evaluations, and local files on disk."
      >
        <p className="text-sm text-foreground">
          Are you sure you want to delete <strong>{deleteTarget?.title}</strong>?
        </p>
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="outline" onClick={() => setDeleteTarget(null)} disabled={deleting}>
            Cancel
          </Button>
          <Button variant="destructive" onClick={handleDelete} disabled={deleting}>
            {deleting ? "Deleting..." : "Delete Permanently"}
          </Button>
        </div>
      </Dialog>
    </div>
  );
}
