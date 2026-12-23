# Language models

An `llm` player asks a language model what to do, through [SPADE-LLM](https://spadeagents.eu/docs/spade_llm/). It needs
[an extra](../getting-started/installation.md#language-models) and a model, by its
[LiteLLM name](https://docs.litellm.ai/docs/providers):

=== "In your computer"

    ```bash
    spade-catan play --players llm,bdi --llm-model ollama/llama3.2 --web
    ```

=== "From a provider"

    ```bash
    export OPENAI_API_KEY=...    # the variable that your provider uses
    spade-catan play --players llm,bdi --llm-model openai/gpt-4o-mini --web
    ```

Several models can play together, each with its name:

```bash
spade-catan compare --players llm:openai/gpt-4o-mini,llm:ollama/llama3.2 --games 10
```

| Option | Variable | |
| --- | --- | --- |
| `--llm-model NAME` | `SPADE_LLM_MODEL` | The model of the players that are just `llm`. |
| `--llm-url URL` | `SPADE_LLM_BASE_URL` | The address of its API, if it is not the usual one. |

!!! warning "Time and cost"
    A model is asked dozens of times per game, and a comparison has many games. Try one game first. While an `llm` plays,
    each decision may take up to 120 seconds; `--think` changes it.

## What it is asked

- It receives the game in a few lines and its legal options, numbered, so it does not have to know the format of the
  actions. If there is only one option, it is not asked.
- Each question is a new conversation. What it remembers is a **plan** that it writes for itself, and receives in the
  next question.
- It can propose trades, once per turn, and answers those of the others, with counter-offers.
- If its answer cannot be understood, the decision fails and the referee plays for it.

The page shows the reasons that the model gives. They need not be how it really chose.

## Your own prompts

Write [an asynchronous agent](asynchronous-agents.md) that asks the model as you want, or a subclass of
[`LLMPlayer`](../reference/players.md#spade_catan.llm_player.LLMPlayer).
