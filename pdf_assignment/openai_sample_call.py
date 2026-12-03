from openai import OpenAI
from openai.types.chat import ChatCompletionUserMessageParam

from pdf_assignment.read_config import get_config_value

client = OpenAI(api_key=get_config_value('openai', 'open_api_key'))

def get_completion(prompt, model="gpt-4o-mini"):
    if len(prompt) < 1:
        return "Please enter a valid prompt."

    temperatures = [0, 0.5, 0.7, 1, 2]
    for temperature in temperatures:
        print(f"Temperature= {temperature}:")
        retry = True
        while retry:
            try:
                messages: list[ChatCompletionUserMessageParam] = [
                    {"role": "user", "content": prompt}
                ]
                response = client.chat.completions.create(
                    model=model,
                    messages=messages,
                    temperature=temperature,
                )
                print(response.choices[0].message.content)
                retry = False
            except Exception as e:
                if hasattr(e, "body") and isinstance(e.body, dict):
                    if "message" in e.body:
                        print(e.body["message"])
                else:
                    print(str(e))
                retry = False
    return "Completed!"

if __name__ == "__main__":
    print(get_completion(""))
