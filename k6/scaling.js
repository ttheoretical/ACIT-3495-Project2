import http from 'k6/http';
import { check } from 'k6';

const target = __ENV.AUTH_URL || 'http://127.0.0.1:5001/login';
const username = __ENV.AUTH_USERNAME;
const password = __ENV.AUTH_PASSWORD;

if (!username || !password) {
  throw new Error('Set AUTH_USERNAME and AUTH_PASSWORD for the demo login account.');
}

export const options = {
  stages: [
    { duration: '2m', target: 2 },   // low demand baseline
    { duration: '2m', target: 10 },  // increasing demand
    { duration: '4m', target: 50 },  // sustained high demand for scale-out
    { duration: '2m', target: 10 },  // decreasing demand
    { duration: '3m', target: 2 },   // low demand for scale-in
  ],
  thresholds: {
    http_req_failed: ['rate<0.05'],
  },
};

export default function () {
  const response = http.post(
    target,
    JSON.stringify({ username, password }),
    { headers: { 'Content-Type': 'application/json' } },
  );

  check(response, {
    'login returns HTTP 200': (r) => r.status === 200,
    'response includes a token': (r) => {
      try {
        return Boolean(JSON.parse(r.body).token);
      } catch {
        return false;
      }
    },
  });
}
