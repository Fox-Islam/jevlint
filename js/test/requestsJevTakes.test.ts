import { strict as assert } from 'node:assert';
import { describe, it } from 'node:test';
import { Catalogue } from '../src/catalogue/catalogue.js';
import { JevLintError } from '../src/exceptions/jevLintError.js';
import { Linter } from '../src/lint/linter.js';
import { StaticLinter } from '../src/lint/staticLinter.js';
import { Probe } from '../src/probe/probe.js';
import { Query } from '../src/query/query.js';
import { Report } from '../src/report/report.js';
import { fakeClient } from './helpers/fake.js';

const IMAGE = '"state":{"photo":"img-1"},"assets":{"img-1":{"type":"image","format":"png","data_base64":"aGk="}}';
const BOX = `{${IMAGE},"questions":{"mug":{"type":"box","instructions":"the coffee mug in \`photo\`"}}}`;

function ids(json: string, jev = '1.16'): string[] {
    const catalogue = Catalogue.load().forJev(jev);
    const report = new Report({ source: 'test', catalogueVersion: catalogue.version });
    new StaticLinter(catalogue).run(Query.fromJson(json), report);

    return report.findings().map((finding) => finding.checkId);
}

const asked = (question: string): string => `{"state":"Charged twice.","questions":{"q":${question}}}`;
const choice = (criteria: string): string => asked(`{"type":"choice","instructions":"Which team should handle this message?","criteria":${criteria}}`);
const score = (criteria: string): string => asked(`{"type":"score","instructions":"How severe is the problem described?","criteria":${criteria}}`);
const levels = (count: number): string => JSON.stringify(Array.from({ length: count }, (_, n) => `Level ${n} of the rubric`));

/**
 * What the API accepted and refused when each shape was sent to it by hand, on
 * 2026-12-16 against `jev-1.13.0`, `jev-1.14.0` and `jev-1.16.0`
 */
describe('the requests Jev takes', () => {
    it('takes a box from the version that answers one', () => {
        assert.deepEqual(ids(BOX, '1.13'), ['question/unknown-type']);
        assert.deepEqual(ids(BOX, '1.14'), []);
        assert.deepEqual(ids(BOX, '1.16'), []);
    });

    it('reports a box with no image', () => {
        const without = '{"state":{"photo":"img-1"},"questions":{"mug":{"type":"box","instructions":"the coffee mug in `photo`"}}}';

        assert.deepEqual(ids(without, '1.14'), ['box/no-image']);
        assert.deepEqual(ids(without.replace('"questions"', '"assets":{},"questions"'), '1.16'), ['box/no-image']);
        assert.deepEqual(ids(without, '1.13'), ['question/unknown-type']);
    });

    const criteria: [string, string, string[]][] = [
        ['options described by objects', choice('{"billing":{"covers":["charges"]},"other":{"covers":["anything else"]}}'), []],
        ['options described by lists', choice('{"billing":["charges"],"other":["anything else"]}'), []],
        ['an option described by a number', choice('{"billing":1,"other":"Anything else"}'), ['choice/description-not-text']],
        ['an option described by a boolean', choice('{"billing":true,"other":"Anything else"}'), ['choice/description-not-text']],
        ['levels that are objects', score('[{"means":"cosmetic"},{"means":"money lost"}]'), []],
        ['a level that is a null', score('[null,"Money lost"]'), ['score/levels-not-text']],
        ['a level that is a number', score('[1,"Money lost"]'), ['score/levels-not-text']],
        ['levels that are all numbers', score('[1,2]'), ['score/numeric-levels']],
        ['ten levels', score(levels(10)), []],
        ['eleven levels', score(levels(11)), ['score/too-many-levels']],
    ];

    for (const [name, query, expected] of criteria) {
        it(`reports criteria where the API refuses them: ${name}`, () => {
            assert.deepEqual(ids(query), expected);
        });
    }

    it('recognises a catch-all inside a structured description', () => {
        const query = Query.fromJson(choice('{"billing":{"covers":["charges"]},"misc":{"covers":["anything else"]}}'));

        assert.equal(query.questions[0]?.hasFallbackOption(), true);
    });

    it('counts only a full build id as a pin', () => {
        const pinned = (model: string): string[] => ids(`{"model":"${model}","state":"Charged twice.","questions":{"q":{"type":"noul","instructions":"Is this message about billing?","criteria":{"true":"It is","false":"It is not"}}}}`);

        assert.deepEqual(pinned('jev-1.16.0'), []);
        assert.deepEqual(pinned('typesafe/jev-1.16'), []);
        assert.deepEqual(pinned('typesafe/jev-1.16.0'), ['query/floating-model']);
        assert.deepEqual(pinned('jev-1.16'), ['query/floating-model']);
        assert.deepEqual(pinned('jev-preview'), ['query/floating-model']);
    });

    it('matches a full build id to the version its rules are for', async () => {
        const notes = async (model: string): Promise<string> => (await Linter.rulesOnly().forJev('1.16')
            .check(Query.fromJson(`{"model":"${model}","state":"x","questions":{}}`)))
            .notes().map((note) => note.message).join('\n');

        assert.ok(!(await notes('jev-1.16.0')).includes('names jev-'));
        assert.ok(!(await notes('typesafe/jev-1.16')).includes('names typesafe/'));
        assert.ok((await notes('typesafe/jev-1.14')).includes('against its own with Jev 1.14.'));
        assert.ok((await notes('jev-1.13.0')).includes('Check it against its own with Jev 1.13.'));
        assert.ok((await notes('jev-1.15.0')).includes('holds no rules for 1.15.'));
    });

    it('leaves out the checks that would read a placeholder for an image', async () => {
        const { client, calls } = fakeClient({}, 0.02);
        const report = await Linter.make(client).check(Query.fromJson(BOX));
        const skipped = report.skippedNotes().map((note) => note.message).join('\n');

        assert.equal(calls.length, 0);
        assert.ok(skipped.includes('mug is a `box` question'));
        assert.ok(skipped.includes('carries images'));
    });

    it('refuses to probe a query carrying images', async () => {
        const { client } = fakeClient({}, 0.02);

        await assert.rejects(
            new Probe(client).run(Query.fromJson(BOX)),
            (error: JevLintError) => error instanceof JevLintError && error.message.includes('carries images'),
        );
    });
});
