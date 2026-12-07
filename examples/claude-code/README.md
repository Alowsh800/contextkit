# Claude Code integration (optional)

This example adds a manual `/contextkit` skill to Claude Code. It helps plan a focused set of source files using a reviewed ContextKit inventory, without loading the entire project or automatically running commands.

## Setup

1. Install ContextKit using the instructions in the root README.
2. Review [contextkit/SKILL.md](contextkit/SKILL.md). Copy it into your project's `.claude/skills/contextkit/SKILL.md`, creating the directories if necessary. Do not overwrite an existing skill without reviewing it.
3. In your own terminal, from the target project root, run:

   ```sh
   contextkit . --agent claude --budget 8000
   ```

4. Inspect the inventory for confidential paths or warnings. Share only the information you are comfortable sending to the AI provider.
5. In Claude Code, invoke `/contextkit` and provide the reviewed inventory and the task you want to accomplish.

The skill is manually invoked and does not grant extra tool permissions. It does not install software, execute commands, or edit your project's configuration. ContextKit's inventory is generated locally, but any information you share with Claude becomes subject to the service's data handling policies.

The example uses the documented [Claude Code skills format](https://code.claude.com/docs/en/skills). It is not an official Anthropic integration. Actual token savings depend on the task and the agent's behavior; the inventory budget does not cap the model's total usage.
