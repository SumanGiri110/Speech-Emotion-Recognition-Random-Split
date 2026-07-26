import { z } from 'zod';
import { insertProfileSchema, insertSessionSchema, insertAlertSchema, profiles, sessions, alerts } from './schema';

export const errorSchemas = {
  validation: z.object({
    message: z.string(),
    field: z.string().optional(),
  }),
  notFound: z.object({
    message: z.string(),
  }),
  unauthorized: z.object({
    message: z.string(),
  }),
};

export const api = {
  profiles: {
    me: {
      method: 'GET' as const,
      path: '/api/profiles/me' as const,
      responses: {
        200: z.custom<typeof profiles.$inferSelect>(),
        401: errorSchemas.unauthorized,
        404: errorSchemas.notFound,
      }
    },
    list: {
      method: 'GET' as const,
      path: '/api/profiles' as const,
      input: z.object({
        role: z.string().optional(),
        supervisorId: z.number().optional(),
        status: z.string().optional()
      }).optional(),
      responses: {
        200: z.array(z.custom<typeof profiles.$inferSelect>()),
      },
    },
    get: {
      method: 'GET' as const,
      path: '/api/profiles/:id' as const,
      responses: {
        200: z.custom<typeof profiles.$inferSelect>(),
        404: errorSchemas.notFound,
      },
    },
    update: {
      method: 'PUT' as const,
      path: '/api/profiles/:id' as const,
      input: insertProfileSchema.partial(),
      responses: {
        200: z.custom<typeof profiles.$inferSelect>(),
        400: errorSchemas.validation,
        404: errorSchemas.notFound,
      },
    }
  },
  sessions: {
    list: {
      method: 'GET' as const,
      path: '/api/sessions' as const,
      input: z.object({
        employeeId: z.number().optional(),
        status: z.string().optional()
      }).optional(),
      responses: {
        200: z.array(z.custom<typeof sessions.$inferSelect>()),
      },
    },
    create: {
      method: 'POST' as const,
      path: '/api/sessions' as const,
      input: insertSessionSchema,
      responses: {
        201: z.custom<typeof sessions.$inferSelect>(),
        400: errorSchemas.validation,
      },
    },
    update: {
      method: 'PUT' as const,
      path: '/api/sessions/:id' as const,
      input: insertSessionSchema.partial(),
      responses: {
        200: z.custom<typeof sessions.$inferSelect>(),
        400: errorSchemas.validation,
        404: errorSchemas.notFound,
      },
    },
  },
  alerts: {
    list: {
      method: 'GET' as const,
      path: '/api/alerts' as const,
      input: z.object({
        employeeId: z.string().optional(),
        resolved: z.boolean().optional(),
        level: z.string().optional()
      }).optional(),
      responses: {
        200: z.array(z.custom<typeof alerts.$inferSelect>()),
      },
    },
    create: {
      method: 'POST' as const,
      path: '/api/alerts' as const,
      input: insertAlertSchema,
      responses: {
        201: z.custom<typeof alerts.$inferSelect>(),
        400: errorSchemas.validation,
      },
    },
    resolve: {
      method: 'PUT' as const,
      path: '/api/alerts/:id/resolve' as const,
      responses: {
        200: z.custom<typeof alerts.$inferSelect>(),
        404: errorSchemas.notFound,
      }
    }
  }
};

export const ws = {
  send: {
    statusUpdate: z.object({ 
      isOnline: z.boolean(),
      currentEmotion: z.string().optional(),
      riskLevel: z.string().optional(),
      cameraEnabled: z.boolean().optional(),
      micEnabled: z.boolean().optional()
    }),
    alert: z.object({
      type: z.string(),
      message: z.string()
    })
  },
  receive: {
    employeeUpdate: z.object({
      employeeId: z.number(),
      update: z.any() // statusUpdate payload
    }),
    newAlert: z.object({
      alertId: z.number(),
      employeeId: z.number(),
      type: z.string(),
      message: z.string()
    })
  }
}

export function buildUrl(path: string, params?: Record<string, string | number>): string {
  let url = path;
  if (params) {
    Object.entries(params).forEach(([key, value]) => {
      if (url.includes(`:${key}`)) {
        url = url.replace(`:${key}`, String(value));
      }
    });
  }
  return url;
}
