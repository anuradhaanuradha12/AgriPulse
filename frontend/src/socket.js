import { io } from "socket.io-client";
import { API_BASE, getToken } from "./api";

let socket = null;

export function getSocket() {
  if (!socket) {
    socket = io(API_BASE || undefined, { transports: ["websocket", "polling"], reconnection: true });
    // Re-subscribe to rooms after reconnects
    socket.on("connect", () => {
      for (const farmId of subscribed) socket.emit("subscribe", { token: getToken(), farm_id: farmId });
      if (adminSubscribed) socket.emit("subscribe", { token: getToken() });
    });
  }
  return socket;
}

const subscribed = new Set();
let adminSubscribed = false;

export function subscribeFarm(farmId) {
  const s = getSocket();
  subscribed.add(farmId);
  if (s.connected) s.emit("subscribe", { token: getToken(), farm_id: farmId });
}

export function subscribeAdmin() {
  const s = getSocket();
  adminSubscribed = true;
  if (s.connected) s.emit("subscribe", { token: getToken() });
}

export function disconnectSocket() {
  subscribed.clear(); adminSubscribed = false;
  if (socket) { socket.disconnect(); socket = null; }
}
