import test from "node:test";
import assert from "node:assert/strict";
import {
  buildPublicDriveShareUrl,
  buildUrlWithFileParam,
  canUseWebShare,
  copyShareUrlToClipboard,
  nativeShareUrl,
  parseShareFileId,
  resolveDeepLinkStep,
  syncFileQueryParam,
} from "../src/components/drive/driveShareLink.ts";

test("parseShareFileId extracts valid positive integer file IDs and rejects invalid values", () => {
  assert.equal(parseShareFileId("?file=1088"), 1088);
  assert.equal(parseShareFileId("?view=files&sub=12&file=42"), 42);
  assert.equal(parseShareFileId(""), null);
  assert.equal(parseShareFileId("?view=files"), null);
  assert.equal(parseShareFileId("?file=0"), null);
  assert.equal(parseShareFileId("?file=-5"), null);
  assert.equal(parseShareFileId("?file=abc"), null);
  assert.equal(parseShareFileId("?file=12.5"), null);
  assert.equal(parseShareFileId("?file=12abc"), null);
});

test("buildPublicDriveShareUrl uses provided origin, encodes token, and sets sub/file cleanly", () => {
  assert.equal(
    buildPublicDriveShareUrl({
      origin: "https://ksp-pdf-signer.p2p.inut.io.vn/",
      token: "abc-123_XYZ",
    }),
    "https://ksp-pdf-signer.p2p.inut.io.vn/d/abc-123_XYZ",
  );

  assert.equal(
    buildPublicDriveShareUrl({
      origin: "http://127.0.0.1:2032",
      token: "tok1",
      fileId: 1088,
    }),
    "http://127.0.0.1:2032/d/tok1?file=1088",
  );

  assert.equal(
    buildPublicDriveShareUrl({
      origin: "https://custom.example.com",
      token: "tok/special",
      subId: 55,
      fileId: 1088,
    }),
    "https://custom.example.com/d/tok%2Fspecial?sub=55&file=1088",
  );

  // Folder URL omits invalid/null fileId and subId
  assert.equal(
    buildPublicDriveShareUrl({
      origin: "https://custom.example.com",
      token: "tok1",
      subId: 0,
      fileId: -1,
    }),
    "https://custom.example.com/d/tok1",
  );
});

test("copyShareUrlToClipboard uses navigator.clipboard when available", async () => {
  let written = "";
  const origNav = globalThis.navigator;
  Object.defineProperty(globalThis, "navigator", {
    configurable: true,
    value: {
      clipboard: {
        writeText: async (text) => {
          written = text;
        },
      },
    },
  });
  try {
    const ok = await copyShareUrlToClipboard("https://example.test/d/tok?file=9");
    assert.equal(ok, true);
    assert.equal(written, "https://example.test/d/tok?file=9");
  } finally {
    Object.defineProperty(globalThis, "navigator", { configurable: true, value: origNav });
  }
});

test("copyShareUrlToClipboard falls back to hidden textarea + execCommand when clipboard API fails", async () => {
  const origNav = globalThis.navigator;
  const origDoc = globalThis.document;
  let execCalled = false;
  let appendedNode = null;
  let removedNode = null;
  let selectedRange = null;

  Object.defineProperty(globalThis, "navigator", {
    configurable: true,
    value: {
      clipboard: {
        writeText: async () => {
          throw new Error("NotAllowedError");
        },
      },
    },
  });
  Object.defineProperty(globalThis, "document", {
    configurable: true,
    value: {
      body: {
        appendChild: (node) => {
          appendedNode = node;
        },
        removeChild: (node) => {
          removedNode = node;
        },
      },
      createElement: () => ({
        value: "",
        style: {},
        attrs: {},
        setAttribute(k, v) {
          this.attrs[k] = v;
        },
        focus() {},
        select() {},
        setSelectionRange(start, end) {
          selectedRange = [start, end];
        },
      }),
      execCommand: (cmd) => {
        if (cmd === "copy") {
          execCalled = true;
          return true;
        }
        return false;
      },
    },
  });

  try {
    const target = "https://example.test/d/tok?file=1088";
    const ok = await copyShareUrlToClipboard(target);
    assert.equal(ok, true);
    assert.equal(execCalled, true);
    assert.equal(appendedNode?.value, target);
    assert.equal(appendedNode, removedNode);
    assert.deepEqual(selectedRange, [0, target.length]);
  } finally {
    Object.defineProperty(globalThis, "navigator", { configurable: true, value: origNav });
    Object.defineProperty(globalThis, "document", { configurable: true, value: origDoc });
  }
});

test("nativeShareUrl handles shared, AbortError, failure, and unsupported cleanly", async () => {
  const origNav = globalThis.navigator;
  try {
    Object.defineProperty(globalThis, "navigator", { configurable: true, value: {} });
    assert.equal(canUseWebShare(), false);
    assert.equal(
      await nativeShareUrl({ title: "Video", url: "https://example.test/d/t?file=1" }),
      "unsupported",
    );

    let sharedPayload = null;
    Object.defineProperty(globalThis, "navigator", {
      configurable: true,
      value: {
        share: async (data) => {
          sharedPayload = data;
        },
      },
    });
    assert.equal(canUseWebShare(), true);
    assert.equal(
      await nativeShareUrl({ title: "Video", url: "https://example.test/d/t?file=1" }),
      "shared",
    );
    assert.deepEqual(sharedPayload, { title: "Video", url: "https://example.test/d/t?file=1" });

    Object.defineProperty(globalThis, "navigator", {
      configurable: true,
      value: {
        share: async () => {
          const err = new Error("User cancelled");
          err.name = "AbortError";
          throw err;
        },
      },
    });
    assert.equal(
      await nativeShareUrl({ title: "Video", url: "https://example.test/d/t?file=1" }),
      "aborted",
    );

    Object.defineProperty(globalThis, "navigator", {
      configurable: true,
      value: {
        share: async () => {
          throw new Error("Permission denied");
        },
      },
    });
    assert.equal(
      await nativeShareUrl({ title: "Video", url: "https://example.test/d/t?file=1" }),
      "failed",
    );
  } finally {
    Object.defineProperty(globalThis, "navigator", { configurable: true, value: origNav });
  }
});

test("syncFileQueryParam adds and clears ?file via history.replaceState preserving other params", () => {
  const origWin = globalThis.window;
  const calls = [];
  const fakeWin = {
    location: {
      href: "https://example.test/d/tok1?view=files&sub=7",
      pathname: "/d/tok1",
      search: "?view=files&sub=7",
      hash: "",
    },
    history: {
      state: { k: 1 },
      replaceState: (state, _title, nextUrl) => {
        calls.push({ state, nextUrl });
        const u = new URL(nextUrl, "https://example.test");
        fakeWin.location.href = u.href;
        fakeWin.location.pathname = u.pathname;
        fakeWin.location.search = u.search;
        fakeWin.location.hash = u.hash;
      },
    },
  };
  Object.defineProperty(globalThis, "window", { configurable: true, value: fakeWin });
  try {
    syncFileQueryParam(1088);
    assert.equal(calls.length, 1);
    assert.equal(calls[0].nextUrl, "/d/tok1?view=files&sub=7&file=1088");

    syncFileQueryParam(null);
    assert.equal(calls.length, 2);
    assert.equal(calls[1].nextUrl, "/d/tok1?view=files&sub=7");
  } finally {
    Object.defineProperty(globalThis, "window", { configurable: true, value: origWin });
  }
});

test("buildUrlWithFileParam preserves other params and hash while setting or clearing ?file=", () => {
  assert.equal(
    buildUrlWithFileParam("https://example.test/d/tok1?view=files&sub=9#top", 1076),
    "/d/tok1?view=files&sub=9&file=1076#top",
  );
  assert.equal(
    buildUrlWithFileParam("https://example.test/d/tok1?view=files&file=1076#top", null),
    "/d/tok1?view=files#top",
  );
});

test("resolveDeepLinkStep waits for subfolder (?sub=&file=) without wiping ?file= early", () => {
  const base = {
    hasData: true,
    loading: false,
    modeReady: true,
    displayMode: "files",
    currentSubId: null,
    rootFolderId: 173,
    pendingSubId: 200,
    waitingSubId: null,
    pendingFileId: 1090,
    currentItemIds: [1074, 1088],
    albumReady: false,
    albumError: false,
    albumItemIds: [],
  };

  // Step 1: must open subfolder first, NOT clear_invalid_file!
  assert.deepEqual(resolveDeepLinkStep(base), { type: "open_sub", subId: 200 });

  // Step 2: while waitingSubId is in flight (even before loading flips true), must wait!
  assert.deepEqual(
    resolveDeepLinkStep({ ...base, pendingSubId: null, waitingSubId: 200 }),
    { type: "wait" },
  );

  // Step 3: subfolder loaded -> finds 1090 in current items!
  assert.deepEqual(
    resolveDeepLinkStep({
      ...base,
      pendingSubId: null,
      waitingSubId: null,
      currentSubId: 200,
      currentItemIds: [1090, 1091],
    }),
    { type: "open_file", fileId: 1090, source: "current" },
  );
});

test("resolveDeepLinkStep waits for modeReady and album load before resolving Album-mode deep-links", () => {
  const base = {
    hasData: true,
    loading: false,
    modeReady: false,
    displayMode: "files",
    currentSubId: null,
    rootFolderId: 90,
    pendingSubId: null,
    waitingSubId: null,
    pendingFileId: 500,
    currentItemIds: [],
    albumReady: false,
    albumError: false,
    albumItemIds: [],
  };

  // Commit 1 before displayMode transitions to "album": modeReady is false -> MUST wait!
  assert.deepEqual(resolveDeepLinkStep(base), { type: "wait" });

  // Commit 2 after displayMode="album" committed, album still loading -> MUST wait!
  assert.deepEqual(
    resolveDeepLinkStep({ ...base, modeReady: true, displayMode: "album" }),
    { type: "wait" },
  );

  // Commit 3 after albumData loaded -> finds file #500 in album media!
  assert.deepEqual(
    resolveDeepLinkStep({
      ...base,
      modeReady: true,
      displayMode: "album",
      albumReady: true,
      albumItemIds: [499, 500, 501],
    }),
    { type: "open_file", fileId: 500, source: "album" },
  );

  // Invalid file ID after albumData loaded -> clears gracefully!
  assert.deepEqual(
    resolveDeepLinkStep({
      ...base,
      modeReady: true,
      displayMode: "album",
      albumReady: true,
      albumItemIds: [499, 501],
    }),
    { type: "clear_invalid_file" },
  );
});
