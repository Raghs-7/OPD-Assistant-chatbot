import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { Kiosk } from "../src/features/kiosk/Kiosk";
import { type Prompt } from "../src/api/screening";

const api = vi.fn<typeof fetch>();
const token = "demo-session";
const button = (name: string) => screen.getByRole("button", { name });
const input = () => screen.getByRole("textbox", { name: "Your answer" });
function prompt(
  text: string,
  field = "symptoms",
  choices: string[] = [],
): Prompt {
  return {
    language: "en",
    text,
    field,
    choices,
    complete: field === "complete",
    urgent: false,
  };
}
const start = (interview = false) =>
  Response.json(
    {
      token,
      session_ttl_seconds: 120,
      prompt: { ...prompt("What are your symptoms?"), interview },
    },
    { status: 201 },
  );
const noContent = () => new Response(null, { status: 204 });

beforeEach(() => {
  api.mockReset();
  vi.stubGlobal("fetch", api);
  render(<Kiosk />);
});

async function begin(interview = false) {
  const user = userEvent.setup();
  api.mockResolvedValueOnce(start(interview));
  await user.click(screen.getByRole("checkbox"));
  await user.click(button("Start screening"));
  expect(await screen.findByText("What are your symptoms?")).toBeVisible();
  return user;
}

test("requires explicit consent before creating a session", async () => {
  const user = userEvent.setup();
  await user.click(button("Start screening"));
  expect(screen.getByRole("alert")).toHaveTextContent("consent");
  expect(api).not.toHaveBeenCalled();
  await begin();
  expect(api).toHaveBeenCalledWith(
    "/api/v1/sessions",
    expect.objectContaining({
      method: "POST",
      body: '{"consent":true,"language":"en","interview":true}',
    }),
  );
  expect(sessionStorage.length + localStorage.length).toEqual(0);
});

test("an open story can go straight to review and a visit checklist without losing a draft", async () => {
  const user = await begin(true);
  const story = "My fingers buzz. I went to a clinic twice.";
  const preparation = [
    "Bring any previous prescriptions.",
    "Bring your medication list.",
  ];
  const review = {
    ...prompt("Please review. " + story, "review", ["Confirm"]),
    interview: true,
    preparation,
  };
  api
    .mockResolvedValueOnce(
      Response.json({
        ...prompt("What changed after those visits?", "followup", ["Skip"]),
        interview: true,
        limited: true,
      }),
    )
    .mockResolvedValueOnce(Response.json(review))
    .mockResolvedValueOnce(
      Response.json({
        ...prompt("Thanks for sharing.", "complete"),
        interview: true,
        preparation,
      }),
    )
    .mockResolvedValueOnce(Response.json({ channels: [] }))
    .mockResolvedValueOnce(noContent());
  expect(screen.queryByRole("button", { name: "Review now" })).toBeNull();
  expect(screen.queryByText(/sample answer/)).toBeNull();
  await user.type(input(), story + "{Enter}");
  expect(screen.getByRole("log")).toHaveTextContent("I kept your description");
  await user.type(input(), "A detail");
  expect(button("Review now")).toBeDisabled();
  expect(button("Skip")).toBeDisabled();
  await user.clear(input());
  await user.click(button("Review now"));
  expect(JSON.parse(String(api.mock.calls[2]?.[1]?.body)).text).toBe(
    "Review now",
  );
  expect(screen.queryByRole("button", { name: "Review now" })).toBeNull();
  const checklist = () =>
    screen.getByRole("region", { name: "What to bring to your visit" });
  for (const item of preparation) expect(checklist()).toHaveTextContent(item);
  await user.click(button("Confirm"));
  expect(screen.getAllByRole("listitem")).toHaveLength(2);
  for (const item of preparation) expect(checklist()).toHaveTextContent(item);
  await user.click(button("Finish and clear chat"));
  expect(screen.queryByText(preparation[0]!)).toBeNull();
  expect(screen.queryByRole("log")).toBeNull();
});

test("Hindi review is offered once and urgent guidance suppresses routine reminders", async () => {
  const user = await begin(true);
  const action = "अभी समीक्षा करें";
  api
    .mockResolvedValueOnce(
      Response.json({
        ...prompt("कब शुरू हुआ?", "followup", [action]),
        language: "hi",
        interview: true,
      }),
    )
    .mockResolvedValueOnce(
      Response.json({
        ...prompt("Seek emergency care now", "complete"),
        urgent: true,
        interview: true,
        preparation: ["Routine visit checklist"],
        limited: true,
      }),
    );
  await user.type(input(), "मुझे चक्कर आते हैं।{Enter}");
  expect(button(action)).toBeEnabled();
  await user.type(
    screen.getByRole("textbox"),
    "I suddenly have slurred speech{Enter}",
  );
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Seek emergency care now",
  );
  expect(screen.queryByText("Routine visit checklist")).toBeNull();
  expect(screen.queryByText(/I kept your description/)).toBeNull();
});

test("Ravi can report symptoms and choose frequency and severity", async () => {
  const user = await begin();
  const choices = ["Rarely", "Occasionally", "Frequently", "All the time"];
  api
    .mockResolvedValueOnce(
      Response.json(prompt("How often?", "frequency", choices)),
    )
    .mockResolvedValueOnce(
      Response.json(
        prompt(
          "How severe?",
          "severity",
          Array.from({ length: 10 }, (_, i) => String(i + 1)),
        ),
      ),
    )
    .mockResolvedValueOnce(
      Response.json(prompt("When did it start?", "duration")),
    );
  const symptoms = "I have been having frequent headaches and dizziness.";
  await user.type(input(), symptoms + "{Enter}");
  for (const option of choices) expect(button(option)).toBeVisible();
  await user.click(button("Frequently"));
  await user.click(button("7"));
  expect(screen.getByRole("log")).toHaveTextContent("When did it start?");
  expect(
    api.mock.calls
      .slice(1)
      .map(([, options]) => JSON.parse(String(options?.body)).text),
  ).toEqual([symptoms, "Frequently", "7"]);
  expect(api).toHaveBeenLastCalledWith(
    "/api/v1/turns",
    expect.objectContaining({
      headers: expect.objectContaining({ Authorization: "Bearer " + token }),
    }),
  );
});

test("retry reuses the turn identifier without duplicating a patient's answer", async () => {
  const user = await begin();
  api
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce(Response.json(prompt("How often?", "frequency")));
  await user.type(input(), "dizziness");
  await user.click(button("Send answer"));
  expect(screen.getByRole("alert")).toHaveTextContent("retry");
  await user.click(button("Retry"));
  expect(api.mock.calls[2]?.[1]?.body).toEqual(api.mock.calls[1]?.[1]?.body);
  expect(JSON.parse(String(api.mock.calls[2]?.[1]?.body)).turn_id).toBeTruthy();
  expect(screen.getAllByText("dizziness")).toHaveLength(1);
});

test("urgent advice immediately replaces the input and choices", async () => {
  const user = await begin();
  api
    .mockResolvedValueOnce(
      Response.json({
        ...prompt("Seek emergency assistance.", "complete"),
        urgent: true,
      }),
    )
    .mockResolvedValueOnce(noContent());
  await user.type(input(), "Worst headache of my life{Enter}");
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Seek emergency assistance.",
  );
  expect(screen.queryByRole("textbox")).toBeNull();
  await user.click(button("Finish and clear chat"));
  expect(api).toHaveBeenLastCalledWith(
    "/api/v1/sessions",
    expect.objectContaining({ method: "DELETE" }),
  );
  expect(screen.queryByRole("log")).toBeNull();
  expect(screen.getByRole("checkbox")).not.toBeChecked();
});

test("feedback leaves the draft in place and ending requires confirmation", async () => {
  const user = await begin();
  api.mockResolvedValueOnce(noContent()).mockResolvedValueOnce(noContent());
  await user.type(input(), "headache");
  await user.click(button("Feedback"));
  expect(button("Submit feedback")).toBeDisabled();
  await user.click(screen.getByRole("radio", { name: "4 stars" }));
  await user.type(
    screen.getByLabelText("Comments (optional)"),
    "Easy to follow",
  );
  await user.click(button("Submit feedback"));
  expect(api).toHaveBeenLastCalledWith(
    "/api/v1/feedback",
    expect.objectContaining({
      body: '{"rating":4,"comment":"Easy to follow"}',
    }),
  );
  await user.click(button("End chat"));
  await user.click(button("Keep chatting"));
  expect(input()).toHaveValue("headache");
  await user.click(button("End chat"));
  await user.click(button("End and clear"));
  expect(screen.getByRole("checkbox")).not.toBeChecked();
});

test("an expired token clears answers from the kiosk", async () => {
  const user = await begin();
  api.mockResolvedValueOnce(new Response(null, { status: 401 }));
  await user.type(input(), "sensitive detail{Enter}");
  expect(screen.getByRole("status")).toHaveTextContent("expired");
  expect(document.body.textContent).not.toContain("sensitive detail");
});

test("page navigation clears the chat and requests server deletion", async () => {
  await begin();
  api.mockResolvedValueOnce(noContent());
  act(() => {
    window.dispatchEvent(new Event("pagehide"));
  });
  expect(api).toHaveBeenLastCalledWith(
    "/api/v1/sessions",
    expect.objectContaining({ method: "DELETE", keepalive: true }),
  );
  expect(screen.queryByRole("log")).toBeNull();
});

test("idle expiry uses the lifetime supplied by the server, even with help open", async () => {
  const user = await begin();
  const now = Date.now();
  await user.click(button("Help"));
  api.mockResolvedValueOnce(noContent());
  vi.spyOn(Date, "now").mockReturnValue(now + 121_000);
  act(() => {
    document.dispatchEvent(new Event("visibilitychange"));
  });
  expect(screen.getByRole("status")).toHaveTextContent("expired");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.queryByRole("log")).toBeNull();
});

test("a late failure from a previous session cannot clear the new visitor’s chat", async () => {
  const user = await begin();
  let resolve!: (result: Response) => void;
  api
    .mockReturnValueOnce(
      new Promise<Response>((done) => {
        resolve = done;
      }),
    )
    .mockResolvedValueOnce(noContent());
  await user.type(input(), "old visit{Enter}");
  await user.click(button("End chat"));
  await user.click(button("End and clear"));
  const nextUser = await begin();
  await nextUser.type(input(), "next visit");
  await act(async () => {
    resolve(new Response(null, { status: 401 }));
  });
  expect(input()).toHaveValue("next visit");
});

test("team sign-in presents separate clinical and staff entry points outside the chat", async () => {
  const user = userEvent.setup();
  await user.click(button("Team"));
  expect(screen.getByRole("link", { name: "Doctor sign-in" })).toHaveAttribute(
    "href",
    "/doctor",
  );
  expect(
    screen.getByRole("link", { name: "Staff and admin sign-in" }),
  ).toHaveAttribute("href", "/staff");
  await user.click(button("Close"));
  await begin();
  expect(screen.queryByRole("button", { name: "Team" })).toBeNull();
});

test("withdrawal requires confirmation and can be retried after a network error", async () => {
  const user = await begin();
  api
    .mockResolvedValueOnce(Response.json(prompt("Report ready.", "complete")))
    .mockResolvedValueOnce(Response.json({ channels: [] }))
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce(noContent());
  await user.type(input(), "Confirm{Enter}");
  await user.click(button("Withdraw consent"));
  await user.click(button("Cancel"));
  expect(api).toHaveBeenCalledTimes(3);
  await user.click(button("Withdraw consent"));
  await user.click(button("Withdraw and delete"));
  expect(screen.getByRole("alert")).toHaveTextContent(
    "couldn’t confirm deletion",
  );
  expect(screen.getByRole("log")).toHaveTextContent("Report ready");
  await user.click(button("Withdraw and delete"));
  expect(api).toHaveBeenLastCalledWith(
    "/api/v1/consent",
    expect.objectContaining({
      method: "DELETE",
      headers: { Authorization: "Bearer " + token },
    }),
  );
  expect(screen.getByRole("status")).toHaveTextContent("Consent withdrawn");
  expect(screen.queryByRole("log")).toBeNull();
});

test("expired withdrawal clears the screen without claiming deletion", async () => {
  const user = await begin();
  api.mockResolvedValueOnce(new Response(null, { status: 401 }));
  await user.type(input(), "draft");
  await user.click(button("End chat"));
  await user.click(button("End and clear"));
  expect(api).toHaveBeenLastCalledWith(
    "/api/v1/consent",
    expect.objectContaining({ method: "DELETE" }),
  );
  expect(screen.getByRole("status")).toHaveTextContent(
    "couldn’t confirm deletion",
  );
  expect(screen.queryByRole("textbox")).toBeNull();
});

test("Hindi consent, help and feedback use the selected language", async () => {
  const user = userEvent.setup();
  await user.click(screen.getByRole("checkbox"));
  await user.selectOptions(screen.getByRole("combobox"), "hi");
  expect(document.documentElement.lang).toBe("hi");
  expect(screen.getByRole("checkbox")).not.toBeChecked();
  expect(screen.getByText("केवल काल्पनिक जानकारी दें।")).toBeVisible();
  await user.click(button("सहायता"));
  expect(screen.getByRole("dialog")).toHaveTextContent("सहमति कैसे वापस लें");
  await user.click(button("बंद करें"));
  await user.click(button("जाँच शुरू करें"));
  expect(screen.getByRole("alert")).toHaveTextContent("सहमति दें");
  expect(api).not.toHaveBeenCalled();
  api.mockResolvedValueOnce(
    Response.json({
      token,
      session_ttl_seconds: 120,
      prompt: { ...prompt("आपको क्या परेशानी है?"), language: "hi" },
    }),
  );
  await user.click(screen.getByRole("checkbox"));
  await user.click(button("जाँच शुरू करें"));
  expect(api).toHaveBeenCalledWith(
    "/api/v1/sessions",
    expect.objectContaining({
      body: '{"consent":true,"language":"hi","interview":true}',
    }),
  );
  expect(screen.getByRole("log")).toHaveTextContent("आपको क्या परेशानी है?");
  await user.click(button("फ़ीडबैक"));
  expect(screen.getByRole("radio", { name: "5 स्टार" })).toBeVisible();
  expect(button("फ़ीडबैक भेजें")).toBeDisabled();
});

test("language changes update the current prompt without sending a draft or losing history", async () => {
  const user = await begin();
  api
    .mockResolvedValueOnce(
      Response.json(prompt("When did it start?", "duration")),
    )
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce(
      Response.json({
        ...prompt("सिर दर्द कब शुरू हुआ?", "duration", ["छोड़ें"]),
        language: "hi",
      }),
    )
    .mockResolvedValueOnce(Response.json(prompt("How severe?", "severity")));
  await user.type(input(), "headache{Enter}three days");
  const select = screen.getByRole("combobox");
  await user.selectOptions(select, "hi");
  expect(screen.getByRole("alert")).toHaveTextContent("couldn’t change");
  expect(input()).toHaveValue("three days");
  expect(select).toHaveValue("en");
  await user.selectOptions(select, "hi");
  expect(api).toHaveBeenLastCalledWith(
    "/api/v1/language",
    expect.objectContaining({
      method: "POST",
      body: '{"language":"hi"}',
      headers: expect.objectContaining({ Authorization: "Bearer " + token }),
    }),
  );
  expect(screen.getByLabelText("आपका जवाब")).toHaveValue("three days");
  expect(button("छोड़ें")).toBeEnabled();
  expect(screen.getByRole("log")).toHaveTextContent("सिर दर्द कब शुरू हुआ?");
  expect(screen.getByRole("log")).not.toHaveTextContent("When did it start?");
  expect(screen.getAllByText("headache")).toHaveLength(1);
  await user.click(button("जवाब भेजें"));
  await waitFor(() => expect(document.documentElement.lang).toBe("en"));
  expect(
    screen.getByText("सिर दर्द कब शुरू हुआ?").closest("[lang]"),
  ).toHaveAttribute("lang", "hi");
  expect(screen.getByRole("log")).toHaveTextContent("How severe?");
  expect(
    api.mock.calls.filter(([url]) => url === "/api/v1/turns"),
  ).toHaveLength(2);
});

test("an expired language change erases the previous patient's draft", async () => {
  const user = await begin();
  api.mockResolvedValueOnce(new Response(null, { status: 401 }));
  await user.type(input(), "private draft");
  await user.selectOptions(screen.getByRole("combobox"), "hi");
  expect(screen.getByRole("status")).toHaveTextContent("expired");
  expect(screen.queryByRole("textbox")).toBeNull();
});
