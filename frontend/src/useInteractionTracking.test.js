import test from "node:test";
import assert from "node:assert/strict";
import { useInteractionTracking } from "./useInteractionTracking.js";

test("tracking remains inert for every lifecycle and claimed consent; no network or DOM access", () => {
  const originalFetch = globalThis.fetch;
  const doc = Object.getOwnPropertyDescriptor(globalThis, "document");
  globalThis.fetch = () => { throw new Error("Unexpected tracking request"); };
  Object.defineProperty(globalThis, "document", {configurable:true,get(){throw new Error("Unexpected DOM access");}});
  try {
    for (const status of ["ready","running","paused","break","completed","cancelled"]) {
      for (const consent of [null, true, false]) {
        const result = useInteractionTracking({sessionId:"one",snapshot:{id:"one",evaluation_id:"eval",status},consent});
        assert.equal(result.active,false);
        assert.equal(result.status,"awaiting_scope_approval");
      }
    }
    for (const snapshot of [null,{id:"one"},{id:"other",evaluation_id:"eval"}]) {
      assert.equal(useInteractionTracking({sessionId:"one",snapshot}).status,"not_applicable");
    }
  } finally {
    globalThis.fetch=originalFetch;
    if(doc) Object.defineProperty(globalThis,"document",doc); else delete globalThis.document;
  }
});
