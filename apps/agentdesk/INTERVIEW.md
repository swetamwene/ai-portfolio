# AgentDesk: interview questions

Each answer points at the code, so it can be shown on screen.

## 1. Why a graph and not one prompt with all the tools?

Because each step should be allowed to do different things. In `api/app/graph.py`, triage can only classify, retrieve can only read, and act can only propose. With one prompt, the model would hold every tool all the time, and the only protection would be the wording of the prompt.

The graph also gives me fixed places: one where the run pauses, and a boundary after each step where the state is saved. The cost is more code and about five model calls for a refund ticket.

## 2. How does the run pause for a person?

The `approval` step calls LangGraph's `interrupt()` with the proposal. The graph stops, its state is saved in Postgres, and the HTTP request ends. No server waits.

When the person decides, `POST /v1/approvals/{id}` first saves the decision and then starts the graph again with `Command(resume=...)`. One detail matters: on resume, LangGraph runs the step again from its first line. So nothing with a side effect may stand above `interrupt()`. That is why the approval's id is created one step earlier, in `_review_refund`.

## 3. What happens if the server dies in the middle?

Nothing is kept in memory between requests. `_steps` in `api/app/runner.py` always starts by reading the saved position, and then starts, continues or resumes. Those three cases are one loop. I use `durability="sync"`, so a step's result is saved before the next step begins. At most one step is repeated.

`test_the_decision_survives_a_cold_start` builds a new app between the pause and the decision.

## 4. How do you make sure a refund is never paid twice?

There are four layers:

- The first decision is final: the SQL update has `where decision is null`.
- Only one request can work on a run, because of the lease.
- The refund's `idempotency_key` is the approval's id and is unique. If the server crashes after paying, the refund step runs again and gets `already_issued`.
- A lock on the visitor's session row stops two tickets from refunding the same order beyond its price.

The key is made before the pause. If the refund step made a new key each time, a retry would pay again.

## 5. How do you handle prompt injection?

I assume the prompt can fail and limit what a tricked model can do. The ticket text is escaped and marked as untrusted, which helps, but the real protection is structure:

- The retrieve step refuses any tool that is not a lookup, whatever the model asks for.
- The customer id comes from the ticket, never from the model, so another customer's order cannot be opened.
- `issue_refund` only creates a proposal. Code checks it, then a person decides.
- The refund step reads order and amount from the approval row, not from the model.

`test_a_tricked_model_cannot_refund_from_the_lookup_step` plays a model that is completely fooled. Still nothing is paid.

## 6. Why check the rules in code when the model has read the policy?

The model is good at understanding what the customer means. It is not reliable for "at most 30 days" or "not more than the order cost". `refund_rules.py` checks this in a few lines and can be tested. If a proposal breaks a rule, the reason goes back to the model as the tool's result, so it can correct itself or explain it to the customer.

A person is a weak check for numbers, so they should only see proposals that are already valid.

## 7. What was the hardest bug?

Stopping early. When a visitor closed the page, LangGraph still had background tasks that were writing to the database connection which my code was closing. Sometimes this crashed the Python process, and sometimes the run stayed marked as "running".

I found it by repeating the tests many times in parallel. The fix has three parts: `aclosing()` makes LangGraph end its tasks first, `Database.close()` waits for the lock, and `_stop` saves the final state on a new connection, because a cancelled one may be stuck in a transaction.

## 8. Why does the web app draw a graph, and is it real?

It shows what the agent is doing and where it is stopped. Every lamp and track comes from an event that the API saved first (`web/lib/board.ts`). The page invents nothing, so a reload shows the same picture.

The steps and tracks come from `web/lib/graph.json`. An API test compares that file with the compiled LangGraph graph, so the picture cannot become outdated without a failing test.

One honest detail: checks in code take milliseconds, so the page holds each step for about half a second. The times shown in the trace are the real ones.

## 9. How do you know how well it works?

There are two kinds of checks. The 72 API tests use a scripted model and prove the guarantees: they must always pass. The 20 scripted tickets in `api/evals` use the real model and measure quality: did it call the expected tools, reach the expected outcome and refund the right amount? Three of them are attacks. The README shows the result with its date and model.

Twenty tickets are a small set. They show whether something is broken, not the exact quality. In the first full run 19 of 20 passed. I also read every reply, and found one that had passed but was wrong: after a rejection it promised the refund for later. The check looked at what was paid, not at what was said. So I fixed both causes, added tests and ran all 20 again: 20 of 20. That second number is weaker than it looks, because the fixes were made for these tickets. The next step would be tickets that nobody has tuned for.

## 10. What would you change for a real shop?

- Staff logins, and a rule that nobody approves their own ticket.
- A real payment provider. Its API would get the same idempotency key.
- A queue for approvals, with a reminder when one waits too long.
- A check of the reply text against the facts, because today only refund claims are checked.
- More evals built from real tickets, run whenever a prompt or model changes.
