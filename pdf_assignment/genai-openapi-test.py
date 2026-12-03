from openai import OpenAI

client = OpenAI(
  api_key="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"
)

response = client.responses.create(
  model="gpt-5-nano",
  input="write a haiku about ai",
  store=True,
)

print(response.output_text)
