'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');

const NATIVE = /\.(dylib|jnilib)$/;

function runTool(command, args, options = {}) {
    return execFileSync(command, args, { encoding: 'utf8', maxBuffer: 16 * 1024 * 1024, ...options });
}

function developerIdentity(keychain, run = runTool) {
    const args = ['find-identity', '-v', '-p', 'codesigning'];
    if (keychain) args.push(keychain);
    const match = /\b([0-9A-F]{40}) "Developer ID Application:/.exec(run('security', args));
    return match ? match[1] : null;
}

function signJarNatives(lib, identity, keychain, run = runTool) {
    const signed = [];
    for (const name of fs.readdirSync(lib).filter(file => file.endsWith('.jar')).sort()) {
        const jar = path.resolve(lib, name);
        const natives = run('unzip', ['-Z1', jar]).split(/\r?\n/).filter(entry => NATIVE.test(entry));
        if (!natives.length) continue;
        const staging = fs.mkdtempSync(path.join(os.tmpdir(), 'onto-sign-'));
        try {
            run('unzip', ['-q', jar, ...natives, '-d', staging]);
            for (const entry of natives) {
                run('codesign', ['--force', '--timestamp', '--options', 'runtime', '--sign', identity,
                    ...(keychain ? ['--keychain', keychain] : []), path.join(staging, entry)]);
                signed.push(name + '!' + entry);
            }
            run('zip', ['-q', jar, ...natives], { cwd: staging });
        } finally {
            fs.rmSync(staging, { recursive: true, force: true });
        }
    }
    return signed;
}

module.exports = { developerIdentity, signJarNatives };
