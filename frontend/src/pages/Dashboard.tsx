import * as React from "react";
import { ArrowRight, FolderPlus, Trash2 } from "lucide-react";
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

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">Resume Projects</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Manage your resume optimization workspaces, track progress, and inspect evaluations.
          </p>
        </div>
        <Button onClick={() => setCreateOpen(true)}>
          <FolderPlus className="h-4 w-4" />
          New Project
        </Button>
      </div>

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
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-12 text-center">
            <FolderPlus className="h-10 w-10 text-muted-foreground" />
            <h2 className="mt-4 text-lg font-semibold">No resume projects yet</h2>
            <p className="mt-1 max-w-md text-sm text-muted-foreground">
              Create your first project to upload an existing resume and walk through analysis,
              scoring, feedback, rewriting, and ATS-friendly PDF export.
            </p>
            <Button className="mt-5" onClick={() => setCreateOpen(true)}>
              Create First Project
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {projects.map((project) => (
            <Card key={project.id} className="flex flex-col justify-between">
              <CardHeader>
                <div className="flex items-start justify-between gap-2">
                  <CardTitle className="line-clamp-1">{project.title}</CardTitle>
                  <Badge variant="secondary" className="capitalize">
                    {project.current_stage.replace("_", " ")}
                  </Badge>
                </div>
                <CardDescription>
                  {project.target_role ? `Target: ${project.target_role}` : "General optimization"}
                  {project.target_seniority ? ` (${project.target_seniority})` : ""}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <p className="text-xs text-muted-foreground">
                  Updated {formatDate(project.updated_at)}
                </p>
                <div className="flex items-center justify-between gap-2">
                  <Link
                    to={`/projects/${project.id}`}
                    className="inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline"
                  >
                    Open Workspace
                    <ArrowRight className="h-3.5 w-3.5" />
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
          <div>
            <label htmlFor="project-title" className="mb-1.5 block text-sm font-medium">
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
          <div>
            <label htmlFor="target-role" className="mb-1.5 block text-sm font-medium">
              Target Role (Optional)
            </label>
            <Input
              id="target-role"
              placeholder="e.g., Senior Platform Engineer"
              value={targetRole}
              onChange={(e) => setTargetRole(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="target-seniority" className="mb-1.5 block text-sm font-medium">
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
