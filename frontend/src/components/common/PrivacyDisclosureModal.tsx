import { ShieldAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";

interface PrivacyDisclosureModalProps {
  open: boolean;
  onClose: () => void;
  onAcknowledge: () => void;
  submitting?: boolean;
}

export function PrivacyDisclosureModal({
  open,
  onClose,
  onAcknowledge,
  submitting = false,
}: PrivacyDisclosureModalProps) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="External AI Processing Disclosure"
      description="Review how your resume data is handled before running AI features."
    >
      <div className="space-y-3 text-sm text-muted-foreground">
        <div className="flex items-start gap-2.5 rounded-md border border-blue-200 bg-blue-50 p-3 text-blue-900 dark:border-blue-900/70 dark:bg-blue-950/40 dark:text-blue-200">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-blue-600 dark:text-blue-400" />
          <p>
            Your original resume files and generated PDFs stay stored locally on your machine.
            Original binary files are never uploaded to Google Gemini.
          </p>
        </div>
        <ul className="list-disc space-y-1.5 pl-5">
          <li>
            Only extracted resume text required for analysis, scoring, questioning, JD matching,
            and rewriting is transmitted to the Google Gemini API.
          </li>
          <li>
            Contact PII (email and phone numbers) is masked before external analysis prompts and
            restored locally.
          </li>
          <li>You can permanently delete a project and all local files at any time.</li>
        </ul>
      </div>
      <div className="mt-6 flex justify-end gap-2">
        <Button variant="outline" onClick={onClose} disabled={submitting}>
          Cancel
        </Button>
        <Button onClick={onAcknowledge} disabled={submitting}>
          {submitting ? "Saving..." : "I Understand & Continue"}
        </Button>
      </div>
    </Dialog>
  );
}
