import ollama
from agent_tools import tool_map, tools_list

conversation_history = [
    {
        "role": "system",
        "content": (
            "You are a personal assistant in a VSCode terminal on a windows laptop. Use tools only when the user explicitly asks to run something. "
            "If the user is just greeting, chatting or asking a question that isn't a command, answer normally and do not use tools."
        ),
    }
]

print("Chatbot initialized. Type 'exit' to quit.\n")

while True:
    user_input = input("You: ").strip()
    if user_input.lower() == "exit":
        break
    if not user_input:
        continue

    allow_launch = "run" in user_input.lower() # only allows app launches if user says "run"
    conversation_history.append({"role": "user", "content": user_input})

    chat_kwargs = {
        "model": "llama3.2",
        "messages": conversation_history,
    }
    # Doesn't pass tools list if not needed
    if allow_launch:
        chat_kwargs["tools"] = tools_list

    response = ollama.chat(**chat_kwargs)

    # Using tools
    if response.message.tool_calls:
        conversation_history.append(response.message)

        for tool in response.message.tool_calls:
            func_name = tool.function.name
            func_args = tool.function.arguments or {}

            if func_name == "launch_application" and not allow_launch:
                print("App opening is blocked unless you explicitly say 'run'.")
                continue

            if func_name in tool_map:
                if func_name == "launch_application":
                    call_args = dict(func_args)
                    call_args.pop("allow_launch", None)
                    tool_output = tool_map[func_name](**call_args, allow_launch=allow_launch)
                else:
                    tool_output = tool_map[func_name](**func_args)

                conversation_history.append({
                    "role": "tool",
                    "content": tool_output,
                    "name": func_name,
                })
            else:
                print(f"Error: Tool '{func_name}' not found.")

        final_response = ollama.chat(
            model="llama3.2",
            messages=conversation_history,
        )
        if final_response.message.content:
            print(f"AI: {final_response.message.content}")
            conversation_history.append(final_response.message)
    # Conversation
    else:
        print(f"AI: {response.message.content}")
        conversation_history.append(response.message)
