import http from 'k6/http';
import { check, sleep } from 'k6';

const target = __ENV.AUTH_URL;
const username = __ENV.AUTH_USERNAME;
const password = __ENV.AUTH_PASSWORD;

if (!target || !username || !password) {
  throw new Error('Required environment variables missing.');
}

export const options = {
  vus: 1,
  duration: '15s',
  thresholds: {
    http_req_failed: ['rate==0'],
    checks: ['rate==1'],
  },
};

export default function () {
  const response = http.post(
    target,
    JSON.stringify({ username, password }),
    {
      headers: { 'Content-Type': 'application/json' },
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

  sleep(1);
}
