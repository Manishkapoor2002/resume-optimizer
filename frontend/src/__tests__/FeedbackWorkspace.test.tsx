import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { FeedbackWorkspace } from "@/components/feedback/FeedbackWorkspace";
import type { ResumeFeedback } from "@/types/api";

const sampleFeedback: ResumeFeedback = {
  id: "fb-1",
  project_id: "proj-1",
  current_batch: 1,
  status: "proposals_ready",
  created_at: "2026-12-06T10:00:00Z",
  updated_at: "2026-12-06T10:00:00Z",
  questions: [
    {
      id: "q_1",
      batch_number: 1,
      section: "experience",
      target_item_id: "exp_1",
      quoted_statement: "Improved application performance.",
      question: "Which bottleneck did you resolve?",
      why_it_matters: "Adds specific technical context.",
      answer: null,
      status: "pending",
    },
  ],
  proposals: [
    {
      id: "prop_1",
      section: "experience",
      target_item_id: "exp_1",
      original_content: "Improved application performance.",
      problem: "Generic claim.",
      recommended_content: "Optimized PostgreSQL indexes and Redis caching.",
      user_modified_content: null,
      required_information: ["Bottleneck"],
      grounded_in_question_ids: ["q_1"],
      priority: "high",
      status: "pending",
    },
  ],
  enriched_profile: {
    contact: {
      full_name: "Jane Doe",
      email: "jane@example.com",
      phone: null,
      location: null,
      linkedin: null,
      github: null,
      portfolio: null,
      other_links: [],
    },
    professional_summary: "Senior Backend Engineer.",
    experience: [],
    skills: { categories: [], uncategorized: ["PostgreSQL", "Redis"] },
    projects: [],
    education: [],
    certifications: [],
    achievements: [],
    publications: [],
    additional_sections: [],
  },
};

describe("FeedbackWorkspace", () => {
  it("handles answering/skipping questions and approving/modifying proposals", async () => {
    const user = userEvent.setup();
    const onGenerateQuestions = vi.fn();
    const onSaveAnswers = vi.fn();
    const onGenerateProposals = vi.fn();
    const onSaveDecisions = vi.fn();

    render(
      <FeedbackWorkspace
        feedback={sampleFeedback}
        busy={false}
        onGenerateQuestions={onGenerateQuestions}
        onSaveAnswers={onSaveAnswers}
        onGenerateProposals={onGenerateProposals}
        onSaveDecisions={onSaveDecisions}
      />
    );

    const answerInput = screen.getByLabelText("Answer for q_1");
    await user.type(answerInput, "Added Redis query cache");
    await user.click(screen.getByRole("button", { name: /save & generate proposals/i }));

    expect(onSaveAnswers).toHaveBeenCalledWith(
      [{ id: "q_1", answer: "Added Redis query cache", status: "answered" }],
      true
    );

    // Modify proposal and save decisions
    await user.click(screen.getByRole("button", { name: /^modify$/i }));
    const modifyBox = screen.getByLabelText("Your Modified Version");
    await user.clear(modifyBox);
    await user.type(modifyBox, "Cut p95 latency via Redis caching.");
    await user.click(screen.getByRole("button", { name: /save proposal decisions/i }));

    expect(onSaveDecisions).toHaveBeenCalledWith([
      {
        id: "prop_1",
        status: "modified",
        user_modified_content: "Cut p95 latency via Redis caching.",
      },
    ]);

    // Toggle enriched profile preview
    await user.click(screen.getByRole("button", { name: /view profile/i }));
    expect(screen.getByText("Senior Backend Engineer.")).toBeInTheDocument();
  });
});
