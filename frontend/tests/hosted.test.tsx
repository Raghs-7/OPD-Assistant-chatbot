import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { Welcome } from "../src/features/kiosk/Welcome";

test.each([false, true])(
  "hosted inference requires separate consent (%s)",
  async (allow) => {
    vi.stubEnv("VITE_OPD_PROVIDER", "hosted");
    const api = vi.fn<typeof fetch>().mockResolvedValue(Response.json({}));
    vi.stubGlobal("fetch", api);
    try {
      const user = userEvent.setup();
      render(
        <Welcome
          onStart={() => {}}
          language="en"
          onLanguage={() => {}}
          notice=""
        />,
      );
      const optional = screen.getByRole("checkbox", { name: /external AI/ });
      expect(optional).not.toBeChecked();
      if (allow) await user.click(optional);
      await user.click(screen.getByRole("checkbox", { name: /fictional/i }));
      await user.click(screen.getByRole("button", { name: "Start screening" }));
      await waitFor(() => expect(api).toHaveBeenCalledOnce());
      const payload = JSON.parse(String(api.mock.calls[0]?.[1]?.body));
      expect(payload.hosted_consent).toBe(allow ? true : undefined);
    } finally {
      vi.unstubAllEnvs();
      vi.unstubAllGlobals();
    }
  },
);
