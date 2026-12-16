<?php

declare(strict_types=1);

namespace Phox\JevLint\Tests;

use Phox\JevLint\Catalogue\Catalogue;
use Phox\JevLint\Exceptions\JevLintException;
use Phox\JevLint\Lint\Linter;
use Phox\JevLint\Lint\StaticLinter;
use Phox\JevLint\Probe\Probe;
use Phox\JevLint\Query\Query;
use Phox\JevLint\Report\Finding;
use Phox\JevLint\Report\Note;
use Phox\JevLint\Report\Report;
use Phox\TypeSafe\Testing\FakeAnswers;
use Phox\TypeSafe\Testing\FakeTypeSafe;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;

/**
 * What the API accepted and refused when each shape was sent to it by hand, on
 * 2026-12-16 against `jev-1.13.0`, `jev-1.14.0` and `jev-1.16.0`
 */
final class RequestsJevTakesTest extends TestCase
{
    private const IMAGE = '"state":{"photo":"img-1"},"assets":{"img-1":{"type":"image","format":"png","data_base64":"aGk="}}';

    private const BOX = '{"mug":{"type":"box","instructions":"the coffee mug in `photo`"}}';

    public function test_a_box_is_taken_from_the_version_that_answers_one(): void
    {
        $query = '{'.self::IMAGE.',"questions":'.self::BOX.'}';

        self::assertSame(['question/unknown-type'], $this->ids($query, '1.13'));
        self::assertSame([], $this->ids($query, '1.14'));
        self::assertSame([], $this->ids($query, '1.16'));
    }

    public function test_a_box_with_no_image_is_reported(): void
    {
        $without = '{"state":{"photo":"img-1"},"questions":'.self::BOX.'}';
        $empty = '{"state":{"photo":"img-1"},"assets":{},"questions":'.self::BOX.'}';

        self::assertSame(['box/no-image'], $this->ids($without, '1.14'));
        self::assertSame(['box/no-image'], $this->ids($empty, '1.16'));
        self::assertSame(['question/unknown-type'], $this->ids($without, '1.13'));
    }

    /** @return iterable<string, array{string, list<string>}> */
    public static function criteria(): iterable
    {
        $choice = static fn (string $criteria): string => '{"type":"choice","instructions":"Which team should handle this message?","criteria":'.$criteria.'}';
        $score = static fn (string $criteria): string => '{"type":"score","instructions":"How severe is the problem described?","criteria":'.$criteria.'}';
        $levels = static fn (int $count): string => (string) json_encode(array_map(static fn (int $n): string => "Level {$n} of the rubric", range(1, $count)));

        yield 'options described by objects' => [$choice('{"billing":{"covers":["charges"]},"other":{"covers":["anything else"]}}'), []];
        yield 'options described by lists' => [$choice('{"billing":["charges"],"other":["anything else"]}'), []];
        yield 'an option described by a number' => [$choice('{"billing":1,"other":"Anything else"}'), ['choice/description-not-text']];
        yield 'an option described by a boolean' => [$choice('{"billing":true,"other":"Anything else"}'), ['choice/description-not-text']];
        yield 'levels that are objects' => [$score('[{"means":"cosmetic"},{"means":"money lost"}]'), []];
        yield 'a level that is a null' => [$score('[null,"Money lost"]'), ['score/levels-not-text']];
        yield 'a level that is a number' => [$score('[1,"Money lost"]'), ['score/levels-not-text']];
        yield 'levels that are all numbers' => [$score('[1,2]'), ['score/numeric-levels']];
        yield 'ten levels' => [$score($levels(10)), []];
        yield 'eleven levels' => [$score($levels(11)), ['score/too-many-levels']];
    }

    /** @param list<string> $expected */
    #[DataProvider('criteria')]
    public function test_criteria_are_reported_where_the_api_refuses_them(string $question, array $expected): void
    {
        self::assertSame($expected, $this->ids('{"state":"Charged twice.","questions":{"q":'.$question.'}}', '1.16'));
    }

    public function test_a_catch_all_is_recognised_inside_a_structured_description(): void
    {
        $query = Query::fromJson('{"questions":{"q":{"type":"choice","instructions":"Which team?","criteria":{"billing":{"covers":["charges"]},"misc":{"covers":["anything else"]}}}}}');

        self::assertTrue($query->questions[0]->hasFallbackOption());
    }

    public function test_only_a_full_build_id_pins_a_request(): void
    {
        $ids = fn (string $model): array => $this->ids('{"model":"'.$model.'","state":"Charged twice.","questions":{"q":{"type":"noul","instructions":"Is this message about billing?","criteria":{"true":"It is","false":"It is not"}}}}', '1.16');

        self::assertSame([], $ids('jev-1.16.0'));
        self::assertSame([], $ids('typesafe/jev-1.16'), 'OpenRouter names a build without its patch number.');
        self::assertSame(['query/floating-model'], $ids('typesafe/jev-1.16.0'));
        self::assertSame(['query/floating-model'], $ids('jev-1.16'));
        self::assertSame(['query/floating-model'], $ids('jev-preview'));
    }

    public function test_a_full_build_id_is_matched_to_the_version_its_rules_are_for(): void
    {
        $notes = static fn (string $model): string => implode("\n", array_map(
            static fn (Note $note): string => $note->message,
            Linter::rulesOnly()->forJev('1.16')->check(Query::fromJson('{"model":"'.$model.'","state":"x","questions":{}}'))->notes(),
        ));

        self::assertStringNotContainsString('names jev-', $notes('jev-1.16.0'));
        self::assertStringNotContainsString('names typesafe/', $notes('typesafe/jev-1.16'));
        self::assertStringContainsString('against its own with Jev 1.14.', $notes('typesafe/jev-1.14'));
        self::assertStringContainsString('Check it against its own with Jev 1.13.', $notes('jev-1.13.0'));
        self::assertStringContainsString('holds no rules for 1.15.', $notes('jev-1.15.0'));
    }

    public function test_images_leave_out_the_checks_that_would_read_a_placeholder(): void
    {
        $fake = FakeTypeSafe::make();
        $fake->alwaysReply(FakeAnswers::make()->only());
        $query = Query::fromJson('{'.self::IMAGE.',"questions":{"mug":{"type":"box","instructions":"the coffee mug in `photo`"}}}');
        $report = Linter::make($fake->client())->check($query);
        $skipped = implode("\n", array_map(static fn (Note $note): string => $note->message, $report->skippedNotes()));

        self::assertSame(0, $report->calls());
        self::assertStringContainsString('mug is a `box` question', $skipped);
        self::assertStringContainsString('carries images', $skipped);
    }

    public function test_a_probe_refuses_a_query_carrying_images(): void
    {
        $this->expectException(JevLintException::class);
        $this->expectExceptionMessage('carries images');

        (new Probe(FakeTypeSafe::make()->client()))->run(Query::fromJson('{'.self::IMAGE.',"questions":'.self::BOX.'}'));
    }

    /** @return list<string> */
    private function ids(string $json, string $jev): array
    {
        $catalogue = Catalogue::load()->forJev($jev);
        $report = new Report('test', $catalogue->version);
        (new StaticLinter($catalogue))->run(Query::fromJson($json), $report);

        return array_map(static fn (Finding $finding): string => $finding->checkId, $report->findings());
    }
}
