const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("pretellDesktop", {
  isDesktop: true,
  openDataFolder: () => ipcRenderer.invoke("pretell:open-data-folder"),
  getDesktopInfo: () => ipcRenderer.invoke("pretell:get-desktop-info"),
});
