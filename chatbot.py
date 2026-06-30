import ollama
from agent_tools import tools_list, tool_map, SAFE_MODE

conversation_history = [
    {
        "role": "system",
        "content": (
            "You are an OS automation assistant. Do NOT call or invoke any external tools unless "
            "the user explicitly asks you to run a tool by name and provides confirmation. "
            "If the user message is a greeting, follow-up question, or general conversation, "
            "do not attempt to use tools. When a tool is requested, describe the exact tool name "
            "and arguments and wait for the user's approval before running anything."
        ),
    }
]

print("Chatbot with Windows OS tools initialized. Type 'exit' to quit.\n")

while True:
    user_input = input("You: ")
    if user_input.strip().lower() == "exit":
        break

    if not user_input.strip():
        continue

    # Require explicit opt-in to allow the model to call tools from this message.
    user_opt_in = user_input.strip().lower().startswith("/run")
    if user_opt_in:
        # remove the /run prefix from the content sent to the model and append as user message
        sent_content = user_input.strip()[4:].strip()
        conversation_history.append({"role": "user", "content": sent_content})
        response = ollama.chat(
            model="llama3.2",
            messages=conversation_history,
            tools=tools_list,
        )
    else:
        # append user message and do not provide tool handles to the model; prevents unprompted tool calls
        conversation_history.append({"role": "user", "content": user_input})
        response = ollama.chat(
            model="llama3.2",
            messages=conversation_history,
            tools=[],
        )

    if response.message.tool_calls:
        conversation_history.append(response.message)

        # If user didn't explicitly opt in with '/run', ignore tool calls.
        if not user_opt_in:
            print("Agent attempted to use tools but you didn't opt in. Prefix your message with '/run' to allow tool usage.")
            conversation_history.append({
                "role": "assistant",
                "content": "I attempted to use tools in my previous response, but the user did not opt in. I will not call tools unless the user prefixes their message with '/run' and confirms execution when prompted."
            })
            continue

        # Summarize requested tool calls for explicit user approval
        requested = []
        for tool in response.message.tool_calls:
            requested.append((tool.function.name, tool.function.arguments or {}))

        print("Agent requested the following tool actions:")
        for i, (name, args) in enumerate(requested, 1):
            print(f"  {i}) {name} with {args}")

        if SAFE_MODE:
            print("SAFE_MODE is enabled — tool execution is blocked by default.")
            allowed = False
        else:
            ans = input("Allow these tool actions? (y/N) ").strip().lower()
            allowed = ans == "y"

        if not allowed:
            print("Tool actions skipped.")
        else:
            for tool in response.message.tool_calls:
                func_name = tool.function.name
                func_args = tool.function.arguments or {}

                print(f"Agent Action: Executing {func_name} with {func_args}")

                if func_name in tool_map:
                    tool_output = tool_map[func_name](**func_args)

                    conversation_history.append({
                        "role": "tool",
                        "content": tool_output,
                        "name": func_name
                    })
                else:
                    print(f"Error: Tool '{func_name}' not found.")

            final_response = ollama.chat(
                model="llama3.2",
                messages=conversation_history
            )
            print(f"AI: {final_response.message.content}")
            conversation_history.append(final_response.message)

    else:
        print(f"AI: {response.message.content}")
        conversation_history.append(response.message)