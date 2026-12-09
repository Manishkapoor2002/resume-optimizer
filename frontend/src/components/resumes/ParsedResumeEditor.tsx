import * as React from "react";
import { Plus, Save, Sparkles, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Dialog, ConfirmDialog } from "@/components/ui/dialog";
import type {
  CertificationItem,
  EducationItem,
  ExperienceItem,
  ParsedResume,
  ProjectItem,
} from "@/types/api";

interface ParsedResumeEditorProps {
  initialData: ParsedResume;
  aiNormalized: boolean;
  saving: boolean;
  parsingAi: boolean;
  onSave: (updated: ParsedResume) => Promise<void>;
  onRunAiParse: () => void;
}

export function ParsedResumeEditor({
  initialData,
  aiNormalized,
  saving,
  parsingAi,
  onSave,
  onRunAiParse,
}: ParsedResumeEditorProps) {
  const [draft, setDraft] = React.useState<ParsedResume>(initialData);
  const [dirty, setDirty] = React.useState(false);
  const [isFullscreen, setIsFullscreen] = React.useState(false);
  const [showUnsavedConfirm, setShowUnsavedConfirm] = React.useState(false);

  React.useEffect(() => {
    setDraft(initialData);
    setDirty(false);
  }, [initialData]);

  const handleCloseFullscreen = () => {
    if (dirty) {
      setShowUnsavedConfirm(true);
    } else {
      setIsFullscreen(false);
    }
  };

  const handleSaveAndExit = async () => {
    await onSave(draft);
    setDirty(false);
    setIsFullscreen(false);
    setShowUnsavedConfirm(false);
  };

  const updateDraft = (updater: (prev: ParsedResume) => ParsedResume) => {
    setDraft((prev) => updater(prev));
    setDirty(true);
  };

  const updateContact = (field: keyof ParsedResume["contact"], value: string) => {
    updateDraft((prev) => ({
      ...prev,
      contact: {
        ...prev.contact,
        [field]: value.trim() ? value : null,
      },
    }));
  };

  const addExperience = () => {
    updateDraft((prev) => ({
      ...prev,
      experience: [
        ...prev.experience,
        {
          id: `exp_${prev.experience.length + 1}`,
          company: "",
          job_title: "",
          start_date: "",
          end_date: "",
          is_current: false,
          location: "",
          responsibilities: [],
          achievements: [],
          technologies: [],
        },
      ],
    }));
  };

  const updateExperience = (idx: number, patch: Partial<ExperienceItem>) => {
    updateDraft((prev) => ({
      ...prev,
      experience: prev.experience.map((item, i) => (i === idx ? { ...item, ...patch } : item)),
    }));
  };

  const removeExperience = (idx: number) => {
    updateDraft((prev) => ({
      ...prev,
      experience: prev.experience.filter((_, i) => i !== idx),
    }));
  };

  const addProject = () => {
    updateDraft((prev) => ({
      ...prev,
      projects: [
        ...prev.projects,
        {
          id: `proj_${prev.projects.length + 1}`,
          name: "New Project",
          role: null,
          date_range: null,
          description: null,
          highlights: [],
          technologies: [],
          url: null,
        },
      ],
    }));
  };

  const updateProject = (idx: number, patch: Partial<ProjectItem>) => {
    updateDraft((prev) => ({
      ...prev,
      projects: prev.projects.map((item, i) => (i === idx ? { ...item, ...patch } : item)),
    }));
  };

  const removeProject = (idx: number) => {
    updateDraft((prev) => ({
      ...prev,
      projects: prev.projects.filter((_, i) => i !== idx),
    }));
  };

  const addEducation = () => {
    updateDraft((prev) => ({
      ...prev,
      education: [
        ...prev.education,
        {
          id: `edu_${prev.education.length + 1}`,
          institution: "University",
          degree: null,
          field_of_study: null,
          start_date: null,
          end_date: null,
          gpa: null,
          highlights: [],
        },
      ],
    }));
  };

  const updateEducation = (idx: number, patch: Partial<EducationItem>) => {
    updateDraft((prev) => ({
      ...prev,
      education: prev.education.map((item, i) => (i === idx ? { ...item, ...patch } : item)),
    }));
  };

  const removeEducation = (idx: number) => {
    updateDraft((prev) => ({
      ...prev,
      education: prev.education.filter((_, i) => i !== idx),
    }));
  };

  const addCertification = () => {
    updateDraft((prev) => ({
      ...prev,
      certifications: [
        ...prev.certifications,
        { name: "New Certification", issuer: null, date: null, credential_id: null },
      ],
    }));
  };

  const updateCertification = (idx: number, patch: Partial<CertificationItem>) => {
    updateDraft((prev) => ({
      ...prev,
      certifications: prev.certifications.map((item, i) => (i === idx ? { ...item, ...patch } : item)),
    }));
  };

  const removeCertification = (idx: number) => {
    updateDraft((prev) => ({
      ...prev,
      certifications: prev.certifications.filter((_, i) => i !== idx),
    }));
  };

  // Render editor content (shared between inline and fullscreen)
  const renderEditorContent = () => (
    <>
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3 border-b pb-4">
        <div>
          <div className="flex items-center gap-2">
            <CardTitle className="text-base">Extracted Resume Structure</CardTitle>
            <Badge variant={aiNormalized ? "success" : "secondary"}>
              {aiNormalized ? "AI Normalized" : "Deterministic Pre-Parse"}
            </Badge>
            {dirty ? <Badge variant="warning">Unsaved Edits</Badge> : null}
          </div>
          <CardDescription className="mt-1">
            Inspect and correct extracted sections before analysis and scoring.
          </CardDescription>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={onRunAiParse} disabled={parsingAi || saving}>
            <Sparkles className="h-3.5 w-3.5" />
            {parsingAi ? "Extracting..." : "Normalize with AI"}
          </Button>
          <Button size="sm" onClick={() => void onSave(draft)} disabled={saving || parsingAi}>
            <Save className="h-3.5 w-3.5" />
            {saving ? "Saving..." : "Save Changes"}
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-6 overflow-y-auto text-sm">
        {/* Contact */}
        <section className="space-y-3">
          <h3 className="font-semibold text-foreground">Contact Information</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <Input
              aria-label="Full Name"
              placeholder="Full Name"
              value={draft.contact.full_name ?? ""}
              onChange={(e) => updateContact("full_name", e.target.value)}
            />
            <Input
              aria-label="Email"
              placeholder="Email"
              value={draft.contact.email ?? ""}
              onChange={(e) => updateContact("email", e.target.value)}
            />
            <Input
              aria-label="Phone"
              placeholder="Phone"
              value={draft.contact.phone ?? ""}
              onChange={(e) => updateContact("phone", e.target.value)}
            />
            <Input
              aria-label="Location"
              placeholder="Location"
              value={draft.contact.location ?? ""}
              onChange={(e) => updateContact("location", e.target.value)}
            />
            <Input
              aria-label="LinkedIn"
              placeholder="LinkedIn URL"
              value={draft.contact.linkedin ?? ""}
              onChange={(e) => updateContact("linkedin", e.target.value)}
            />
            <Input
              aria-label="GitHub"
              placeholder="GitHub URL"
              value={draft.contact.github ?? ""}
              onChange={(e) => updateContact("github", e.target.value)}
            />
          </div>
        </section>

        {/* Summary */}
        <section className="space-y-2">
          <label htmlFor="summary-input" className="block font-semibold text-foreground">
            Professional Summary
          </label>
          <textarea
            id="summary-input"
            rows={3}
            className="glass-field w-full rounded-xl p-2.5 text-sm text-foreground focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/20"
            placeholder="Professional summary..."
            value={draft.professional_summary ?? ""}
            onChange={(e) =>
              updateDraft((prev) => ({
                ...prev,
                professional_summary: e.target.value || null,
              }))
            }
          />
        </section>

        {/* Experience */}
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-foreground">
              Work Experience ({draft.experience.length})
            </h3>
            <Button variant="outline" size="sm" onClick={addExperience}>
              <Plus className="h-3.5 w-3.5" />
              Add Experience
            </Button>
          </div>
          {draft.experience.map((exp, idx) => (
            <div key={exp.id} className="glass-subtle space-y-2.5 rounded-2xl p-3.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-muted-foreground">Role #{idx + 1}</span>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Remove experience ${idx + 1}`}
                  onClick={() => removeExperience(idx)}
                >
                  <Trash2 className="h-4 w-4 text-destructive" />
                </Button>
              </div>
              <div className="grid gap-2 sm:grid-cols-2">
                <Input
                  placeholder="Job Title"
                  value={exp.job_title ?? ""}
                  onChange={(e) => updateExperience(idx, { job_title: e.target.value || null })}
                />
                <Input
                  placeholder="Company"
                  value={exp.company ?? ""}
                  onChange={(e) => updateExperience(idx, { company: e.target.value || null })}
                />
                <Input
                  placeholder="Start Date"
                  value={exp.start_date ?? ""}
                  onChange={(e) => updateExperience(idx, { start_date: e.target.value || null })}
                />
                <Input
                  placeholder="End Date (or Present)"
                  value={exp.end_date ?? ""}
                  onChange={(e) => updateExperience(idx, { end_date: e.target.value || null })}
                />
              </div>
              <textarea
                rows={3}
                placeholder="Responsibilities & achievements (one per line)"
                className="glass-field w-full rounded-xl p-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/20"
                value={[...exp.responsibilities, ...exp.achievements].join("\n")}
                onChange={(e) =>
                  updateExperience(idx, {
                    responsibilities: e.target.value
                      .split("\n")
                      .map((s) => s.trim())
                      .filter(Boolean),
                    achievements: [],
                  })
                }
              />
              <Input
                placeholder="Technologies (comma-separated)"
                value={exp.technologies.join(", ")}
                onChange={(e) =>
                  updateExperience(idx, {
                    technologies: e.target.value
                      .split(",")
                      .map((s) => s.trim())
                      .filter(Boolean),
                  })
                }
              />
            </div>
          ))}
        </section>

        {/* Skills */}
        <section className="space-y-2">
          <h3 className="font-semibold text-foreground">Skills</h3>
          <Input
            aria-label="Uncategorized Skills"
            placeholder="Comma-separated skills (e.g., Python, FastAPI, PostgreSQL)"
            value={[
              ...draft.skills.categories.flatMap((c) => c.items),
              ...draft.skills.uncategorized,
            ].join(", ")}
            onChange={(e) =>
              updateDraft((prev) => ({
                ...prev,
                skills: {
                  categories: [],
                  uncategorized: e.target.value
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean),
                },
              }))
            }
          />
        </section>

        {/* Projects */}
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-foreground">Projects ({draft.projects.length})</h3>
            <Button variant="outline" size="sm" onClick={addProject}>
              <Plus className="h-3.5 w-3.5" />
              Add Project
            </Button>
          </div>
          {draft.projects.map((proj, idx) => (
            <div key={proj.id} className="glass-subtle space-y-2.5 rounded-2xl p-3.5">
              <div className="flex items-center justify-between gap-2">
                <Input
                  placeholder="Project Name"
                  value={proj.name}
                  onChange={(e) => updateProject(idx, { name: e.target.value || "Project" })}
                />
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Remove project ${idx + 1}`}
                  onClick={() => removeProject(idx)}
                >
                  <Trash2 className="h-4 w-4 text-destructive" />
                </Button>
              </div>
              <textarea
                rows={2}
                placeholder="Project highlights (one per line)"
                className="glass-field w-full rounded-xl p-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/20"
                value={proj.highlights.join("\n")}
                onChange={(e) =>
                  updateProject(idx, {
                    highlights: e.target.value
                      .split("\n")
                      .map((s) => s.trim())
                      .filter(Boolean),
                  })
                }
              />
            </div>
          ))}
        </section>

        {/* Education */}
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-foreground">Education ({draft.education.length})</h3>
            <Button variant="outline" size="sm" onClick={addEducation}>
              <Plus className="h-3.5 w-3.5" />
              Add Education
            </Button>
          </div>
          {draft.education.map((edu, idx) => (
            <div key={edu.id} className="glass-subtle grid gap-2 rounded-2xl p-3.5 sm:grid-cols-3">
              <Input
                placeholder="Institution"
                value={edu.institution}
                onChange={(e) => updateEducation(idx, { institution: e.target.value || "Institution" })}
              />
              <Input
                placeholder="Degree"
                value={edu.degree ?? ""}
                onChange={(e) => updateEducation(idx, { degree: e.target.value || null })}
              />
              <div className="flex gap-2">
                <Input
                  placeholder="End Date"
                  value={edu.end_date ?? ""}
                  onChange={(e) => updateEducation(idx, { end_date: e.target.value || null })}
                />
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Remove education ${idx + 1}`}
                  onClick={() => removeEducation(idx)}
                >
                  <Trash2 className="h-4 w-4 text-destructive" />
                </Button>
              </div>
            </div>
          ))}
        </section>

        {/* Certifications */}
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-foreground">
              Certifications ({draft.certifications.length})
            </h3>
            <Button variant="outline" size="sm" onClick={addCertification}>
              <Plus className="h-3.5 w-3.5" />
              Add Certification
            </Button>
          </div>
          {draft.certifications.map((cert, idx) => (
            <div key={`${cert.name}-${idx}`} className="flex items-center gap-2">
              <Input
                placeholder="Certification Name"
                value={cert.name}
                onChange={(e) =>
                  updateCertification(idx, { name: e.target.value || "Certification" })
                }
              />
              <Input
                placeholder="Issuer"
                value={cert.issuer ?? ""}
                onChange={(e) => updateCertification(idx, { issuer: e.target.value || null })}
              />
              <Button
                variant="ghost"
                size="icon"
                aria-label={`Remove certification ${idx + 1}`}
                onClick={() => removeCertification(idx)}
              >
                <Trash2 className="h-4 w-4 text-destructive" />
              </Button>
            </div>
          ))}
        </section>
      </CardContent>
    </>
  );

  return (
    <>
      {/* Inline Card (default view) */}
      {!isFullscreen && (
        <Card>
          {renderEditorContent()}
        </Card>
      )}

      {/* Full-screen Dialog */}
      <Dialog
        open={isFullscreen}
        onClose={handleCloseFullscreen}
        title="Extracted Resume Structure"
        description="Inspect and correct extracted sections before analysis and scoring."
        fullscreen
        onFullscreenChange={setIsFullscreen}
      >
        <div className="flex flex-col h-full">
          <div className="sticky top-0 z-10 bg-background border-b border-border/60 pb-4 mb-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <Badge variant={aiNormalized ? "success" : "secondary"}>
                  {aiNormalized ? "AI Normalized" : "Deterministic Pre-Parse"}
                </Badge>
                {dirty ? <Badge variant="warning">Unsaved Edits</Badge> : null}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button variant="outline" size="sm" onClick={onRunAiParse} disabled={parsingAi || saving}>
                  <Sparkles className="h-3.5 w-3.5" />
                  {parsingAi ? "Extracting..." : "Normalize with AI"}
                </Button>
                <Button size="sm" onClick={() => void onSave(draft)} disabled={saving || parsingAi}>
                  <Save className="h-3.5 w-3.5" />
                  {saving ? "Saving..." : "Save Changes"}
                </Button>
              </div>
            </div>
          </div>
          <div className="flex-1 overflow-y-auto text-sm">
            {renderEditorContent()}
          </div>
        </div>
      </Dialog>

      {/* Unsaved changes confirmation dialog */}
      <ConfirmDialog
        open={showUnsavedConfirm}
        onClose={() => setShowUnsavedConfirm(false)}
        title="Unsaved Changes"
        message="You have unsaved edits. Do you want to save them before closing, or discard your changes?"
        onConfirm={handleSaveAndExit}
        confirmText="Save & Exit"
        cancelText="Discard & Exit"
        variant="default"
      />
    </>
  );
}
