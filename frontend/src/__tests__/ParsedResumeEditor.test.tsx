import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ParsedResumeEditor } from "@/components/resumes/ParsedResumeEditor";
import type { ParsedResume } from "@/types/api";

const sampleParsed: ParsedResume = {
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
  professional_summary: "Backend engineer.",
  experience: [
    {
      id: "exp_1",
      company: "Acme",
      job_title: "Senior Engineer",
      start_date: "2022",
      end_date: "Present",
      is_current: true,
      location: null,
      responsibilities: ["Built APIs"],
      achievements: [],
      technologies: ["Python"],
    },
  ],
  skills: { categories: [], uncategorized: ["Python", "FastAPI"] },
  projects: [],
  education: [],
  certifications: [],
  achievements: [],
  publications: [],
  additional_sections: [],
};

describe("ParsedResumeEditor", () => {
  it("allows editing fields and triggers onSave with updated ParsedResume", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn().mockResolvedValue(undefined);
    const onRunAiParse = vi.fn();

    render(
      <ParsedResumeEditor
        initialData={sampleParsed}
        aiNormalized={false}
        saving={false}
        parsingAi={false}
        onSave={onSave}
        onRunAiParse={onRunAiParse}
      />
    );

    const nameInput = screen.getByLabelText("Full Name");
    await user.clear(nameInput);
    await user.type(nameInput, "Jane A. Doe");

    expect(screen.getByText("Unsaved Edits")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /save changes/i }));
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSave.mock.calls[0][0].contact.full_name).toBe("Jane A. Doe");

    await user.click(screen.getByRole("button", { name: /normalize with ai/i }));
    expect(onRunAiParse).toHaveBeenCalledTimes(1);
  });
});
