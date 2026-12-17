const { test } = require('node:test');
const assert = require('node:assert/strict');
const { connectionConfig, newPool } = require('../lib/db');

test('defaults, Unicode, and a single round of URL decoding', () => {
  assert.equal(connectionConfig({}).database, 'ontocode');
  const config = connectionConfig({ ONTOCODE_DB_URL: 'jdbc:postgresql://localhost/%CE%A9%2500' });
  assert.equal(config.database, 'Ω%00');
  assert.equal(config.port, 5432);
});

test('explicit credentials take precedence over URL fields', () => {
  const config = connectionConfig({
    ONTOCODE_DB_URL: 'postgresql://u%00:p%00@localhost/ok',
    ONTOCODE_DB_USER: 'operator',
    ONTOCODE_DB_PASSWORD: 'test-only'
  });
  assert.equal(config.user, 'operator');
  assert.equal(config.password, 'test-only');
});

for (const [field, env] of Object.entries({
  trailingNull: { ONTOCODE_DB_URL: 'postgresql://localhost/db\0' },
  database: { ONTOCODE_DB_URL: 'postgresql://localhost/db%00' },
  user: { ONTOCODE_DB_URL: 'postgresql://a%00b@localhost/db' },
  password: { ONTOCODE_DB_URL: 'postgresql://a:test-only%00@localhost/db' },
  directUser: { ONTOCODE_DB_USER: 'u\0' },
  directPassword: { ONTOCODE_DB_PASSWORD: 'test-only\0' }
})) {
  test('rejects NUL before pool creation in ' + field, () => {
    assert.throws(() => newPool(env), { message: 'Invalid database connection settings' });
  });
}

test('URL parser errors do not retain credentials', () => {
  assert.throws(() => newPool({ ONTOCODE_DB_URL: 'postgresql://u:test-only@[' }),
    error => error.message === 'Invalid database URL' && !error.input && !error.cause);
});
