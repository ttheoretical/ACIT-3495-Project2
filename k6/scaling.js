import http from 'k6/http';
import { check, sleep } from 'k6';

const target = __ENV.AUTH_URL || 'http://127.0.0.1:5001/login';
const username = __ENV.AUTH_USERNAME;
const password = __ENV.AUTH_PASSWORD;

const quickTest = __ENV.QUICK_TEST === 'true';

if (!username || !password) {
  throw new Error('Set AUTH_USERNAME and AUTH_PASSWORD.');
}

console.log(`Test mode: ${quickTest ? 'QUICK' : 'FULL'}`);

export const options = {
  stages: quickTest
    ? [
        { duration: '10s', target: 1 },
        { duration: '20s', target: 2 },
        { duration: '10s', target: 1 },
      ]
    : [
        { duration: '2m', target: 2 },
        { duration: '2m', target: 10 },
        { duration: '4m', target: 50 },
        { duration: '3m', target: 50 },
        { duration: '2m', target: 10 },
        { duration: '1m', target: 2 },
        { duration: '6m', target: 2 },
      ],

  thresholds: {
    http_req_failed: ['rate<0.05'],
    checks: ['rate>0.95'],
  },

  summaryTrendStats: [
    'avg',
    'min',
    'med',
    'max',
    'p(90)',
    'p(95)',
    'p(99)',
  ],
};

export default function () {
  const response = http.post(
    target,
    JSON.stringify({ username, password }),
    {
      headers: { 'Content-Type': 'application/json' },
      tags: { endpoint: 'login' },
    },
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

  if (quickTest) {
    sleep(1);
  }
}