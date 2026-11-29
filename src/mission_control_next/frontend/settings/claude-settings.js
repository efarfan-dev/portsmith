/* Shows the Claude connection options on Settings and the older Workspace. */
import { el, dialog, link } from "../shared/ui.js";
export async function connectClaude(onChange = () => {}, returnFocus) {
  const { body } = dialog("Connect Claude", { returnFocus });
  body.append(
    el(
      "p",
      "Use your supported Anthropic API account in Settings. Connecting makes comparison available; enabling comparison and sharing source are separate decisions.",
    ),
    link("Open connection settings", "/settings.html"),
  );
}
