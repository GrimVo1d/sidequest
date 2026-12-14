// Test-only shell functions for the GTK JavaScriptCore context in jsc_gtk.py.
"use strict";
globalThis.harnessOutput = "";
function print(value) { globalThis.harnessOutput += String(value) + "\n"; }
function readFile(path) {
  if (!Object.hasOwn(inputs, path)) throw new Error("Missing test input: " + path);
  return inputs[path];
}
function load(path) {
  if (!Object.hasOwn(modules, path)) throw new Error("Missing game module: " + path);
  modules[path]();
}

// The avatar and font harnesses use binary strings, as in the browser.
function btoa(bytes) {
  return Uint8Array.from(bytes, (c) => c.charCodeAt(0)).toBase64();
}
function atob(encoded) {
  return Array.from(Uint8Array.fromBase64(encoded), (b) => String.fromCharCode(b)).join("");
}
