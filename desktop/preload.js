// Sandboxed bridge between the VoiceGen interface and the desktop shell. Exposes only these calls.
"use strict";

const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("voicegen", {
  version: ipcRenderer.sendSync("vg:version"),
  openExternal: (url) => ipcRenderer.invoke("vg:openExternal", url),
  openFolder: (which) => ipcRenderer.invoke("vg:openFolder", which),
  copyText: (text) => ipcRenderer.invoke("vg:copyText", text),
});

// Used only by the local startup-error page (error.html).
contextBridge.exposeInMainWorld("voicegenShell", {
  startupError: () => ipcRenderer.invoke("vg:startupError"),
  retry: () => ipcRenderer.invoke("vg:retry"),
  openLogs: () => ipcRenderer.invoke("vg:openLogs"),
  quit: () => ipcRenderer.invoke("vg:quit"),
});
