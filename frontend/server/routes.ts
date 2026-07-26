import type { Express } from "express";
import type { Server } from "http";
import { WebSocketServer, WebSocket } from "ws";
import { storage } from "./storage";
import { api } from "@shared/routes";
import { z } from "zod";

export async function registerRoutes(
  httpServer: Server,
  app: Express
): Promise<Server> {
  // All API routes and WebSocket handling are now managed by the FastAPI backend.
  // This Express server primarily serves the frontend application.
  // No mock API routes or WebSocket server needed here.

  // Optional: Seed dummy data if needed (consider moving this to backend or a separate script)
  // seedDatabase().catch(console.error);

  return httpServer;
}

// async function seedDatabase() {
//   const profilesList = await storage.getProfilesByRole();
//   if (profilesList.length === 0) {
//     // Create some initial mock profiles
//     const admin = await storage.createProfile({
//       userId: "mock-admin-1",
//       role: "admin",
//       status: "approved",
//     });
    
//     const supervisor = await storage.createProfile({
//       userId: "mock-super-1",
//       role: "supervisor",
//       status: "approved",
//     });
    
//     await storage.createProfile({
//       userId: "mock-emp-1",
//       role: "employee",
//       status: "approved",
//       supervisorId: supervisor.id,
//       currentEmotion: "neutral",
//       riskLevel: "low",
//     });
    
//     await storage.createProfile({
//       userId: "mock-emp-2",
//       role: "employee",
//       status: "pending",
//       supervisorId: supervisor.id,
//     });
//   }
// }
