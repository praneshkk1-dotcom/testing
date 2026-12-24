'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');

const { developerIdentity, signJarNatives } = require('../scripts/signJarNatives');

function libraryDir(names) {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'onto-sign-test-'));
    for (const name of names) fs.writeFileSync(path.join(dir, name), 'jar');
    return dir;
}

test('only the Developer ID identity is used for signing', () => {
    const list = '  1) ' + 'A'.repeat(40) + ' "Apple Development: x"\n  2) ' + 'B'.repeat(40) + ' "Developer ID Application: y"\n';
    assert.equal(developerIdentity('k', () => list), 'B'.repeat(40));
    assert.equal(developerIdentity(null, () => '  0 valid identities found\n'), null);
});

test('each macOS library inside a jar is signed and written back into that jar', () => {
    const lib = libraryDir(['lz4.jar', 'plain.jar', 'notes.txt']);
    const calls = [];
    const run = (command, args) => {
        calls.push([command, ...args]);
        if (args[0] !== '-Z1') return '';
        return args[1].endsWith('lz4.jar') ? 'a/A.class\na/mac/x.dylib\na/linux/x.so\n' : 'a/A.class\n';
    };
    assert.deepEqual(signJarNatives(lib, 'ID', 'chain', run), ['lz4.jar!a/mac/x.dylib']);
    const sign = calls.find(call => call[0] === 'codesign');
    assert.ok(sign.includes('--timestamp') && sign.includes('ID') && sign.includes('chain'));
    const zip = calls.find(call => call[0] === 'zip');
    assert.deepEqual(zip.slice(2), [path.resolve(lib, 'lz4.jar'), 'a/mac/x.dylib']);
    assert.equal(calls.filter(call => call[0] === 'codesign').length, 1);
});
