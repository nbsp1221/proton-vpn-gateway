# Project working principles

## Goals and requirements

- Judge an implementation by the behavior the user wants and how you can verify it. Treat container count, line count, or retaining an existing technology as a goal only when the user's requirements justify it.
- If a proposed approach falls short of the goal, investigate alternatives. Among approaches that meet the requirements, prefer the one that leaves the team with the least custom code to maintain and the simplest operating procedures. If that means changing an approach the user chose, explain why and present the alternative first.
- Preserve the scope of the user's request. For example, “use the app proxy independently” leaves open what should happen when the Tailscale container stops. Ask before making that scenario a requirement.

## Evidence for implementation choices

- Before implementing, check the official documentation and examples for the target version, and inspect how comparable open-source projects solve the same problem in code. Reuse earlier research when the version and operating conditions still match.
- Use Reddit discussions among developers and operators to find real failures and alternatives. Verify the behavior you intend to rely on against upstream code, official documentation, or a reproduction. Stars and upvotes alone do not establish that an approach fits.
- Prefer built-in features and documented configuration when the evidence shows they meet the requirement. When explaining a choice, link to the original source and explain why it applies here.
- If an exception is necessary, identify **the requirement the established approach cannot meet**, **the evidence and alternatives you checked**, and **the smallest change you need to implement**. Implement the exception only after the user explicitly approves that scope.

## Decisions to confirm with the user

- Resolve factual questions from documentation, source code, and prior decisions first. If the facts remain unclear or the user's intent has multiple plausible interpretations, ask an asynchronous question before proceeding with the affected work.
- Ask before introducing a product policy, changing a requirement, or making a decision that is hard to reverse. Give the options and explain what the user would experience with each one.
- Continue within the scope of decisions and approvals already given. While waiting for an answer, pursue research and verification that are independent of that decision.

## Verification and completion

- When you notice a problem, reproduce it and trace the cause before changing code. Compare the proposed fix with upstream documentation and implementations, then repeat the original test. Record what reproduced, what caused it, and what the retest showed. If upstream behavior does not fit, document the evidence and confirm the exception with the user.
- Verify the requested behavior through the path a user actually takes. If traffic must be blocked during an outage, induce the failure and check whether traffic is blocked. If you tested only the app proxy, limit the claim to the app proxy.
- After a proof of concept validates one part of the project, check the remaining requirements and continue with the next authorized task. In the completion report, distinguish the conditions you tested, the results you observed, and the behavior that still needs verification.
