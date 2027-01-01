"""The Snowflake dialect.

Inherits from ANSI.

Based on https://docs.snowflake.com/en/sql-reference-commands.html
"""

from sqlfluff.core.dialects import load_raw_dialect
from sqlfluff.core.parser import (
    AnyNumberOf,
    AnySetOf,
    Anything,
    BaseSegment,
    Bracketed,
    CodeSegment,
    CommentSegment,
    Dedent,
    Delimited,
    IdentifierSegment,
    ImplicitIndent,
    Indent,
    KeywordSegment,
    LiteralSegment,
    Matchable,
    MultiStringParser,
    Nothing,
    OneOf,
    OptionallyBracketed,
    OptionallyDelimited,
    ParseMode,
    Ref,
    RegexLexer,
    RegexParser,
    SegmentGenerator,
    Sequence,
    StringLexer,
    StringParser,
    SymbolSegment,
    TypedParser,
)
from sqlfluff.core.parser.grammar.lookbehind import is_distinct_from_lookbehind
from sqlfluff.dialects import dialect_ansi as ansi
from sqlfluff.dialects.dialect_snowflake_keywords import (
    snowflake_reserved_keywords,
    snowflake_unreserved_keywords,
)

ansi_dialect = load_raw_dialect("ansi")
snowflake_dialect = ansi_dialect.copy_as(
    "snowflake",
    formatted_name="Snowflake",
    docstring="""**Default Casing**: ``UPPERCASE``

**Quotes**: String Literals: ``''``, Identifiers: ``""``

The dialect for
`Snowflake <https://docs.snowflake.com/en/sql-reference.html>`_,
which has much of its syntax inherited from :ref:`postgres_dialect_ref`.""",
)

snowflake_dialect.patch_lexer_matchers(
    [
        # In snowflake, a double single quote resolves as a single quote in the string.
        # https://docs.snowflake.com/en/sql-reference/data-types-text.html#single-quoted-string-constants
        RegexLexer(
            "single_quote",
            r"'([^'\\]|\\.|'')*'",
            CodeSegment,
        ),
        RegexLexer(
            "inline_comment",
            r"(--|#|//)[^\n]*",
            CommentSegment,
            segment_kwargs={"trim_start": ("--", "#", "//")},
        ),
    ]
)

snowflake_dialect.insert_lexer_matchers(
    [
        # Keyword assigner needed for keyword functions.
        StringLexer("parameter_assigner", "=>", CodeSegment),
        StringLexer("right_arrow", "->", CodeSegment),
        RegexLexer("stage_path", r"(?:@[^\s;)]+|'@[^']+')", CodeSegment),
        # Column selector
        # https://docs.snowflake.com/en/sql-reference/sql/select.html#parameters
        RegexLexer("column_selector", r"\$[0-9]+", CodeSegment),
        RegexLexer(
            "dollar_quote",
            r"\$\$.*\$\$",
            CodeSegment,
        ),
        RegexLexer(
            "dollar_literal",
            r"[$][a-zA-Z0-9_.]*",
            CodeSegment,
        ),
        RegexLexer(
            "inline_dollar_sign",
            r"[a-zA-Z_][a-zA-Z0-9_$]*\$[a-zA-Z0-9_$]*",
            CodeSegment,
        ),
        RegexLexer(
            # For use with https://docs.snowflake.com/en/sql-reference/sql/get.html
            # Accepts unquoted file paths that begin file://.
            # Unquoted file paths cannot include special characters.
            "unquoted_file_path",
            r"file://(?:[a-zA-Z]+:|/)+(?:[0-9a-zA-Z\\/_*?-]+)(?:\.[0-9a-zA-Z]+)?",
            CodeSegment,
        ),
        StringLexer("question_mark", "?", CodeSegment),
        StringLexer("exclude_bracket_open", "{-", CodeSegment),
        StringLexer("exclude_bracket_close", "-}", CodeSegment),
    ],
    before="like_operator",
)

# Check for ":=" operator before the equals operator to correctly parse walrus operator
# for Snowflake scripting block statements
# https://docs.snowflake.com/en/developer-guide/snowflake-scripting/variables
snowflake_dialect.insert_lexer_matchers(
    [
        StringLexer("walrus_operator", ":=", CodeSegment),
    ],
    before="equals",
)

snowflake_dialect.bracket_sets("bracket_pairs").add(
    ("exclude", "StartExcludeBracketSegment", "EndExcludeBracketSegment", True)
)

# Set the bare functions
snowflake_dialect.sets("bare_functions").clear()
snowflake_dialect.sets("bare_functions").update(
    [
        "CURRENT_DATE",
        "CURRENT_TIME",
        "CURRENT_TIMESTAMP",
        "CURRENT_USER",
        "LOCALTIME",
        "LOCALTIMESTAMP",
    ]
)

# Add all Snowflake compression types
snowflake_dialect.sets("compression_types").clear()
snowflake_dialect.sets("compression_types").update(
    [
        "AUTO",
        "AUTO_DETECT",
        "GZIP",
        "BZ2",
        "BROTLI",
        "ZSTD",
        "DEFLATE",
        "RAW_DEFLATE",
        "LZO",
        "NONE",
        "SNAPPY",
    ],
)

# Add all Snowflake supported file types
snowflake_dialect.sets("files_types").clear()
snowflake_dialect.sets("files_types").update(
    ["CSV", "JSON", "AVRO", "ORC", "PARQUET", "XML"],
)

snowflake_dialect.sets("warehouse_types").clear()
snowflake_dialect.sets("warehouse_types").update(
    [
        "STANDARD",
        "SNOWPARK-OPTIMIZED",
        "ADAPTIVE",
    ],
)

snowflake_dialect.sets("warehouse_sizes").clear()
snowflake_dialect.sets("warehouse_sizes").update(
    [
        "XSMALL",
        "SMALL",
        "MEDIUM",
        "LARGE",
        "XLARGE",
        "XXLARGE",
        "X2LARGE",
        "XXXLARGE",
        "X3LARGE",
        "X4LARGE",
        "X5LARGE",
        "X6LARGE",
        "X-SMALL",
        "X-LARGE",
        "2X-LARGE",
        "3X-LARGE",
        "4X-LARGE",
        "5X-LARGE",
        "6X-LARGE",
    ],
)

snowflake_dialect.sets("resource_constraints").clear()
snowflake_dialect.sets("resource_constraints").update(
    [
        "STANDARD_GEN_1",
        "STANDARD_GEN_2",
        "MEMORY_1X",
        "MEMORY_1X_x86",
        "MEMORY_16X",
        "MEMORY_16X_x86",
        "MEMORY_64X",
        "MEMORY_64X_x86",
        "MEMORY_256X",
        "MEMORY_256X_x86",
    ],
)

snowflake_dialect.sets("warehouse_scaling_policies").clear()
snowflake_dialect.sets("warehouse_scaling_policies").update(
    [
        "STANDARD",
        "ECONOMY",
    ],
)

snowflake_dialect.sets("refreshmode_types").clear()
snowflake_dialect.sets("refreshmode_types").update(
    ["ADAPTIVE", "AUTO", "CUSTOM_INCREMENTAL", "FULL", "INCREMENTAL"],
)

snowflake_dialect.sets("initialize_types").clear()
snowflake_dialect.sets("initialize_types").update(
    ["ON_CREATE", "ON_SCHEDULE"],
)

snowflake_dialect.sets("data_metric_schedule_types").clear()
snowflake_dialect.sets("data_metric_schedule_types").update(
    ["TRIGGER_ON_CHANGES"],
)

snowflake_dialect.add(
    # Pipe properties shared by CREATE PIPE and DEFINE PIPE
    # https://docs.snowflake.com/en/sql-reference/sql/create-pipe
    PipePropertiesGrammar=Sequence(
        Sequence(
            "AUTO_INGEST",
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
            optional=True,
        ),
        Sequence(
            "ERROR_INTEGRATION",
            Ref("EqualsSegment"),
            Ref("ObjectReferenceSegment"),
            optional=True,
        ),
        Sequence(
            "AWS_SNS_TOPIC",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "INTEGRATION",
            Ref("EqualsSegment"),
            OneOf(
                Ref("QuotedLiteralSegment"),
                Ref("ObjectReferenceSegment"),
            ),
            optional=True,
        ),
    ),
    # Per-cloud external stage parameter blocks (cloud parameters plus the
    # matching directory-table options), shared by CREATE STAGE and
    # DEFINE STAGE so the two grammars cannot drift.
    S3ExternalStageOptionsGrammar=Sequence(
        Ref("S3ExternalStageParameters", optional=True),
        Sequence(
            "DIRECTORY",
            Ref("EqualsSegment"),
            Bracketed(
                Sequence(
                    "ENABLE",
                    Ref("EqualsSegment"),
                    Ref("BooleanLiteralGrammar"),
                ),
                Sequence(
                    "AUTO_REFRESH",
                    Ref("EqualsSegment"),
                    Ref("BooleanLiteralGrammar"),
                    optional=True,
                ),
            ),
            optional=True,
        ),
    ),
    GCSExternalStageOptionsGrammar=Sequence(
        Ref("GCSExternalStageParameters", optional=True),
        Sequence(
            "DIRECTORY",
            Ref("EqualsSegment"),
            Bracketed(
                Sequence(
                    "ENABLE",
                    Ref("EqualsSegment"),
                    Ref("BooleanLiteralGrammar"),
                ),
                Sequence(
                    "AUTO_REFRESH",
                    Ref("EqualsSegment"),
                    Ref("BooleanLiteralGrammar"),
                    optional=True,
                ),
                Sequence(
                    "NOTIFICATION_INTEGRATION",
                    Ref("EqualsSegment"),
                    OneOf(
                        Ref("NakedIdentifierSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    optional=True,
                ),
            ),
            optional=True,
        ),
    ),
    AzureBlobStorageExternalStageOptionsGrammar=Sequence(
        Ref("AzureBlobStorageExternalStageParameters", optional=True),
        Sequence(
            "DIRECTORY",
            Ref("EqualsSegment"),
            Bracketed(
                Sequence(
                    "ENABLE",
                    Ref("EqualsSegment"),
                    Ref("BooleanLiteralGrammar"),
                ),
                Sequence(
                    "AUTO_REFRESH",
                    Ref("EqualsSegment"),
                    Ref("BooleanLiteralGrammar"),
                    optional=True,
                ),
                Sequence(
                    "NOTIFICATION_INTEGRATION",
                    Ref("EqualsSegment"),
                    OneOf(
                        Ref("NakedIdentifierSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    optional=True,
                ),
            ),
            optional=True,
        ),
    ),
    # WORKLOAD_IDENTITY property shared by CREATE USER and ALTER USER,
    # for workload identity federation. TYPE is required.
    # https://docs.snowflake.com/en/user-guide/workload-identity-federation
    WorkloadIdentityPropertyGrammar=Sequence(
        "WORKLOAD_IDENTITY",
        Ref("EqualsSegment"),
        Bracketed(
            Sequence(
                "TYPE",
                Ref("EqualsSegment"),
                OneOf("AWS", "AZURE", "GCP", "OIDC"),
            ),
            AnySetOf(
                Sequence("ARN", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
                Sequence("ISSUER", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
                Sequence("SUBJECT", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
                Sequence(
                    "OIDC_AUDIENCE_LIST",
                    Ref("EqualsSegment"),
                    Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
                ),
            ),
        ),
    ),
    # In snowflake, these are case sensitive even though they're not quoted
    # so they need a different `name` and `type` so they're not picked up
    # by other rules.
    ParameterAssignerSegment=StringParser(
        "=>", SymbolSegment, type="parameter_assigner"
    ),
    LambdaArrowSegment=StringParser("->", SymbolSegment, type="lambda_arrow"),
    FunctionAssignerSegment=StringParser("->", SymbolSegment, type="function_assigner"),
    # Walrus operator for Snowflake scripting block statements
    WalrusOperatorSegment=StringParser(":=", SymbolSegment, type="assignment_operator"),
    QuotedStarSegment=StringParser(
        "'*'",
        IdentifierSegment,
        type="quoted_star",
        trim_chars=("'",),
    ),
    # Any identifier is valid as a semi-structured element in Snowflake
    # as long as it's not a reserved keyword
    # https://docs.snowflake.com/en/sql-reference/identifiers-syntax
    NakedSemiStructuredElementSegment=RegexParser(
        r"[a-zA-Z_][a-zA-Z0-9_$]*",
        CodeSegment,
        type="semi_structured_element",
    ),
    QuotedSemiStructuredElementSegment=TypedParser(
        "double_quote",
        CodeSegment,
        type="semi_structured_element",
    ),
    # Normally, double quotes can't be used for literals. But in a few
    # cases they can (e.g. Tags, Comments).
    DoubleQuotedLiteralSegment=TypedParser(
        "double_quote", LiteralSegment, type="quoted_literal"
    ),
    ColumnIndexIdentifierSegment=RegexParser(
        r"\$[0-9]+",
        IdentifierSegment,
        type="column_index_identifier_segment",
    ),
    LocalVariableNameSegment=RegexParser(
        r"[a-zA-Z0-9_]*",
        CodeSegment,
        type="variable",
    ),
    SnowflakeVariableNameSegment=RegexParser(
        r":[a-zA-Z0-9_]*",
        CodeSegment,
        type="variable",
    ),
    ReferencedVariableNameSegment=RegexParser(
        r"\$[A-Z_][A-Z0-9_]*",
        CodeSegment,
        type="variable",
        trim_chars=("$",),
    ),
    # We use a RegexParser instead of keywords as some (those with dashes) require
    # quotes:
    WarehouseType=OneOf(
        MultiStringParser(
            [
                type
                for type in snowflake_dialect.sets("warehouse_types")
                if "-" not in type
            ],
            CodeSegment,
            type="warehouse_size",
        ),
        MultiStringParser(
            [f"'{type}'" for type in snowflake_dialect.sets("warehouse_types")],
            CodeSegment,
            type="warehouse_size",
        ),
    ),
    # https://docs.snowflake.com/en/sql-reference/sql/create-warehouse
    WarehouseGeneration=MultiStringParser(
        ["'1'", "'2'"],
        CodeSegment,
        type="warehouse_generation",
    ),
    WarehouseSize=OneOf(
        MultiStringParser(
            [
                size
                for size in snowflake_dialect.sets("warehouse_sizes")
                if "-" not in size
            ],
            CodeSegment,
            type="warehouse_size",
        ),
        MultiStringParser(
            [f"'{size}'" for size in snowflake_dialect.sets("warehouse_sizes")],
            CodeSegment,
            type="warehouse_size",
        ),
    ),
    ResourceConstraint=OneOf(
        MultiStringParser(
            [
                size
                for size in snowflake_dialect.sets("resource_constraints")
                if "-" not in size
            ],
            CodeSegment,
            type="resource_constraint",
        ),
        MultiStringParser(
            [f"'{size}'" for size in snowflake_dialect.sets("resource_constraints")],
            CodeSegment,
            type="resource_constraint",
        ),
    ),
    RefreshModeType=OneOf(
        MultiStringParser(
            snowflake_dialect.sets("refreshmode_types"),
            KeywordSegment,
        )
    ),
    InitializeType=OneOf(
        MultiStringParser(
            snowflake_dialect.sets("initialize_types"),
            KeywordSegment,
            type="initialize_type",
        )
    ),
    # DCM projects set this inline in a definition, where the schedule may
    # also be the bare `TRIGGER_ON_CHANGES` keyword.
    # https://docs.snowflake.com/en/user-guide/dcm-projects/dcm-projects-supported-entities
    DataMetricScheduleGrammar=Sequence(
        "DATA_METRIC_SCHEDULE",
        Ref("EqualsSegment"),
        OneOf(
            Ref("QuotedLiteralSegment"),
            MultiStringParser(
                snowflake_dialect.sets("data_metric_schedule_types"),
                KeywordSegment,
            ),
        ),
    ),
    # EXECUTE AS USER <user_name>
    #   [ USE SECONDARY ROLES { ALL | NONE | <role_name> [ , ... ] } ]
    # https://docs.snowflake.com/en/sql-reference/sql/create-dynamic-table
    ExecuteAsUserGrammar=Sequence(
        "EXECUTE",
        "AS",
        "USER",
        Ref("ObjectReferenceSegment"),
        Sequence(
            "USE",
            "SECONDARY",
            "ROLES",
            OneOf(
                "ALL",
                "NONE",
                Delimited(Ref("RoleReferenceSegment")),
            ),
            optional=True,
        ),
    ),
    FrozenWhereGrammar=Sequence(
        "FROZEN",
        "WHERE",
        Bracketed(Ref("ExpressionSegment")),
    ),
    # CREATE/ALTER TASK parameters whose value is an identifier rather than a
    # literal, so they are not covered by the generic <param> = <value> rule.
    # https://docs.snowflake.com/en/sql-reference/sql/create-task
    TaskIdentifierValuedParameterGrammar=Sequence(
        OneOf("ERROR_INTEGRATION", "SUCCESS_INTEGRATION", "FINALIZE"),
        Ref("EqualsSegment"),
        OneOf(
            Ref("ObjectReferenceSegment"),
            Ref("QuotedLiteralSegment"),
        ),
    ),
    CompressionType=OneOf(
        MultiStringParser(
            snowflake_dialect.sets("compression_types"),
            KeywordSegment,
            type="compression_type",
        ),
        MultiStringParser(
            [
                f"'{compression}'"
                for compression in snowflake_dialect.sets("compression_types")
            ],
            CodeSegment,
            type="compression_type",
        ),
    ),
    ScalingPolicy=OneOf(
        MultiStringParser(
            snowflake_dialect.sets("warehouse_scaling_policies"),
            KeywordSegment,
            type="scaling_policy",
        ),
        MultiStringParser(
            [
                f"'{scaling_policy}'"
                for scaling_policy in snowflake_dialect.sets(
                    "warehouse_scaling_policies"
                )
            ],
            CodeSegment,
            type="scaling_policy",
        ),
    ),
    ValidationModeOptionSegment=RegexParser(
        r"'?RETURN_(?:\d+_ROWS|ERRORS|ALL_ERRORS)'?",
        CodeSegment,
        type="validation_mode_option",
    ),
    CopyOptionOnErrorSegment=RegexParser(
        r"'?CONTINUE'?|'?SKIP_FILE(?:_[0-9]+%?)?'?|'?ABORT_STATEMENT'?",
        LiteralSegment,
        type="copy_on_error_option",
    ),
    DynamicTableLagIntervalSegment=RegexParser(
        r"DYNAMIC|'.*'",
        LiteralSegment,
        type="dynamic_table_lag_interval_segment",
    ),
    # Valid characters for CATALOG_SYNC_NAMESPACE_FLATTEN_DELIMITER:
    # 0-9, A-Z, a-z, _, $, -
    CatalogSyncNamespaceFlattenDelimeter=RegexParser(
        r"'[0-9A-Za-z_$-]+'",
        LiteralSegment,
        type="catalog_sync_namespace_flatten_delimeter",
    ),
    DoubleQuotedUDFBody=TypedParser(
        "double_quote",
        CodeSegment,
        type="udf_body",
        trim_chars=('"',),
    ),
    SingleQuotedUDFBody=TypedParser(
        "single_quote",
        CodeSegment,
        type="udf_body",
        trim_chars=("'",),
    ),
    DollarQuotedUDFBody=TypedParser(
        "dollar_quote",
        CodeSegment,
        type="udf_body",
        trim_chars=("$",),
    ),
    # Generic dollar-quoted string literal (e.g. the YAML specification body
    # of CREATE MCP SERVER)
    DollarQuotedLiteralSegment=TypedParser(
        "dollar_quote",
        CodeSegment,
        type="dollar_quoted_literal",
        trim_chars=("$",),
    ),
    StagePath=RegexParser(
        r"(?:@[^\s;)]+|'@[^']+')",
        IdentifierSegment,
        type="stage_path",
    ),
    S3Path=RegexParser(
        # https://docs.aws.amazon.com/AmazonS3/latest/userguide/bucketnamingrules.html
        r"'s3(?:china|gov)?://.*'",
        CodeSegment,
        type="bucket_path",
    ),
    GCSPath=RegexParser(
        # https://cloud.google.com/storage/docs/naming-buckets
        r"'gcs://.*",
        CodeSegment,
        type="bucket_path",
    ),
    AzureBlobStoragePath=RegexParser(
        # https://docs.microsoft.com/en-us/azure/azure-resource-manager/management/resource-name-rules#microsoftstorage
        r"'azure://.*",
        CodeSegment,
        type="bucket_path",
    ),
    UnquotedFilePath=TypedParser(
        "unquoted_file_path",
        CodeSegment,
        type="unquoted_file_path",
    ),
    SnowflakeEncryptionOption=MultiStringParser(
        ["'SNOWFLAKE_FULL'", "'SNOWFLAKE_SSE'"],
        CodeSegment,
        type="stage_encryption_option",
    ),
    S3EncryptionOption=MultiStringParser(
        ["'AWS_CSE'", "'AWS_SSE_S3'", "'AWS_SSE_KMS'", "'NONE'"],
        CodeSegment,
        type="stage_encryption_option",
    ),
    GCSEncryptionOption=MultiStringParser(
        ["'GCS_SSE_KMS'", "'NONE'"],
        CodeSegment,
        type="stage_encryption_option",
    ),
    AzureBlobStorageEncryptionOption=StringParser(
        "'AZURE_CSE'",
        CodeSegment,
        type="stage_encryption_option",
    ),
    FileType=OneOf(
        MultiStringParser(
            snowflake_dialect.sets("file_types"),
            CodeSegment,
            type="file_type",
        ),
        MultiStringParser(
            [f"'{file_type}'" for file_type in snowflake_dialect.sets("file_types")],
            CodeSegment,
            type="file_type",
        ),
    ),
    IntegerSegment=RegexParser(
        # An unquoted integer that can be passed as an argument to Snowflake functions.
        r"[0-9]+",
        LiteralSegment,
        type="integer_literal",
    ),
    SystemFunctionName=RegexParser(
        r"SYSTEM\$([A-Za-z0-9_]*)",
        CodeSegment,
        type="system_function_name",
    ),
    GroupByContentsGrammar=Delimited(
        OneOf(
            Ref("GroupingSetsClauseSegment"),
            Ref("CubeRollupClauseSegment"),
            Ref("ColumnReferenceSegment"),
            # Can `GROUP BY 1`
            Ref("NumericLiteralSegment"),
            # Can `GROUP BY coalesce(col, 1)`
            Ref("ExpressionSegment"),
        ),
        terminators=[
            Ref("GroupByClauseTerminatorGrammar"),
        ],
    ),
    LimitLiteralGrammar=OneOf(
        Ref("NumericLiteralSegment"),
        "NULL",
        # '' and $$$$ are allowed as alternatives to NULL.
        Ref("QuotedLiteralSegment"),
    ),
    DynamicTableTargetLagSegment=OneOf(
        Ref("DynamicTableLagIntervalSegment"),
        "DOWNSTREAM",
    ),
    # The TABLE( ... ) argument type of data metric functions as accepted in
    # the signature positions (ALTER / DROP / GRANT), where columns may be
    # given as datatypes only.
    # https://docs.snowflake.com/en/sql-reference/sql/drop-function
    DataMetricFunctionTableTypeGrammar=Sequence(
        "TABLE",
        Bracketed(
            Delimited(
                OneOf(
                    Sequence(
                        Ref("ParameterNameSegment"),
                        Ref("DatatypeSegment"),
                    ),
                    Ref("DatatypeSegment"),
                ),
            ),
        ),
    ),
    # The TABLE( ... ) argument type as written in CREATE DATA METRIC
    # FUNCTION, where every column must be named.
    # https://docs.snowflake.com/en/sql-reference/sql/create-data-metric-function
    DataMetricFunctionNamedTableTypeGrammar=Sequence(
        "TABLE",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("ParameterNameSegment"),
                    Ref("DatatypeSegment"),
                ),
            ),
        ),
    ),
    StartExcludeBracketSegment=StringParser(
        "{-", SymbolSegment, type="start_exclude_bracket"
    ),
    EndExcludeBracketSegment=StringParser(
        "-}", SymbolSegment, type="end_exclude_bracket"
    ),
    QuestionMarkSegment=StringParser("?", SymbolSegment, type="question_mark"),
    CaretSegment=StringParser("^", SymbolSegment, type="caret"),
    DollarSegment=StringParser("$", SymbolSegment, type="dollar"),
    PatternQuantifierGrammar=Sequence(
        OneOf(
            Ref("PositiveSegment"),
            Ref("StarSegment"),
            Ref("QuestionMarkSegment"),
            Bracketed(
                OneOf(
                    Ref("NumericLiteralSegment"),
                    Sequence(
                        Ref("NumericLiteralSegment"),
                        Ref("CommaSegment"),
                    ),
                    Sequence(
                        Ref("CommaSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                    Sequence(
                        Ref("NumericLiteralSegment"),
                        Ref("CommaSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                ),
                bracket_type="curly",
                bracket_pairs_set="bracket_pairs",
            ),
        ),
        # To put a quantifier into “reluctant mode”.
        Ref("QuestionMarkSegment", optional=True),
        allow_gaps=False,
    ),
    PatternSymbolGrammar=Sequence(
        Ref("SingleIdentifierGrammar"),
        Ref("PatternQuantifierGrammar", optional=True),
        allow_gaps=False,
    ),
    # One or more `|`-delimited alternatives, each a concatenation of one or
    # more operators, like `A B+ | C`.
    PatternAlternativesGrammar=Delimited(
        AnyNumberOf(Ref("PatternOperatorGrammar"), min_times=1),
        delimiter=Ref("BitwiseOrSegment"),
    ),
    PatternOperatorGrammar=OneOf(
        Ref("PatternSymbolGrammar"),
        Sequence(
            OneOf(
                Bracketed(
                    Ref("PatternAlternativesGrammar"),
                    bracket_type="exclude",
                    bracket_pairs_set="bracket_pairs",
                ),
                Bracketed(
                    Ref("PatternAlternativesGrammar"),
                ),
                Sequence(
                    "PERMUTE",
                    Bracketed(
                        Delimited(
                            Ref("PatternSymbolGrammar"),
                        ),
                    ),
                ),
            ),
            # Operators can also be followed by a quantifier.
            Ref("PatternQuantifierGrammar", optional=True),
            allow_gaps=False,
        ),
    ),
    ContextHeadersGrammar=OneOf(
        "CURRENT_ACCOUNT",
        "CURRENT_CLIENT",
        "CURRENT_DATABASE",
        "CURRENT_DATE",
        "CURRENT_IP_ADDRESS",
        "CURRENT_REGION",
        "CURRENT_ROLE",
        "CURRENT_SCHEMA",
        "CURRENT_SCHEMAS",
        "CURRENT_SESSION",
        "CURRENT_STATEMENT",
        "CURRENT_TIME",
        "CURRENT_TIMESTAMP",
        "CURRENT_TRANSACTION",
        "CURRENT_USER",
        "CURRENT_VERSION",
        "CURRENT_WAREHOUSE",
        "LAST_QUERY_ID",
        "LAST_TRANSACTION",
        "LOCALTIME",
        "LOCALTIMESTAMP",
    ),
    ExceptionCodeSegment=Sequence(
        Ref("NegativeSegment"),
        RegexParser(
            r"20[0-9]{3}",
            LiteralSegment,
            type="exception_code",
        ),
    ),
    # https://docs.snowflake.com/en/sql-reference/sql/create-table-constraint
    InlineConstraintGrammar=AnySetOf(
        Sequence(Ref.keyword("NOT", optional=True), "ENFORCED"),
        Sequence(Ref.keyword("NOT", optional=True), "DEFERRABLE"),
        Sequence("INITIALLY", OneOf("DEFERRED", "IMMEDIATE")),
        OneOf("ENABLE", "DISABLE"),
        OneOf("VALIDATE", "NOVALIDATE"),
        OneOf("RELY", "NORELY"),
    ),
    ForeignKeyConstraintGrammar=AnySetOf(
        Sequence("MATCH", OneOf("FULL", "SIMPLE", "PARTIAL")),
        Sequence(
            AnyNumberOf(
                "ON",
                OneOf("UPDATE", "DELETE"),
                OneOf(
                    "CASCADE",
                    Sequence(Ref.keyword("SET"), Ref.keyword("NULL")),
                    Sequence(Ref.keyword("SET"), Ref.keyword("DEFAULT")),
                    "RESTRICT",
                    Sequence("NO", "ACTION"),
                ),
            )
        ),
    ),
    AlterOrReplaceGrammar=OneOf(Sequence("OR", "ALTER"), Ref("OrReplaceGrammar")),
    SearchMethodGrammar=OneOf("GEO", "SUBSTRING", "EQUALITY", "FULL_TEXT"),
    SearchMethodWithTargetGrammar=Sequence(
        Ref("SearchMethodGrammar"),
        Bracketed(
            OneOf(
                Delimited(
                    OneOf(
                        # FULL_TEXT accepts an optional analyzer, e.g.
                        # FULL_TEXT(col1, ANALYZER => 'ENTITY_ANALYZER')
                        Sequence(
                            "ANALYZER",
                            Ref("ParameterAssignerSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            Ref("ColumnReferenceSegment"),
                            AnyNumberOf(Ref("AccessorGrammar")),
                        ),
                    ),
                ),
                Ref("StarSegment"),
            ),
        ),
    ),
    PurposeGrammar=OneOf("STEWARD", "SUPPORT", "ACCESS_APPROVAL"),
    # The optional label a Snowflake Scripting loop can be closed with, and
    # which BREAK and CONTINUE can target.
    # https://docs.snowflake.com/en/developer-guide/snowflake-scripting/loops
    ScriptingLoopLabelGrammar=Ref("NakedIdentifierSegment"),
    # The option list shared by CREATE PROCEDURE and the anonymous
    # procedures introduced by WITH ... AS PROCEDURE ... CALL.
    ProcedureDefinitionOptionsGrammar=AnySetOf(
        Sequence(Ref.keyword("NOT", optional=True), "NULL", optional=True),
        Sequence(
            "LANGUAGE",
            OneOf(
                "JAVA",
                "JAVASCRIPT",
                "PYTHON",
                "SCALA",
                "SQL",
            ),
            optional=True,
        ),
        OneOf(
            Sequence("CALLED", "ON", "NULL", "INPUT"),
            Sequence("RETURNS", "NULL", "ON", "NULL", "INPUT"),
            "STRICT",
            optional=True,
        ),
        OneOf("VOLATILE", "IMMUTABLE", optional=True),
        Sequence(
            "RUNTIME_VERSION",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Ref("CommentEqualsClauseSegment", optional=True),
        Sequence(
            "IMPORTS",
            Ref("EqualsSegment"),
            Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            optional=True,
        ),
        Sequence(
            "SECRETS",
            Ref("EqualsSegment"),
            Bracketed(
                Sequence(
                    Delimited(
                        Sequence(
                            Ref("QuotedLiteralSegment"),
                            Ref("EqualsSegment"),
                            AnyNumberOf(
                                Sequence(
                                    Ref("SingleIdentifierGrammar"),
                                    Ref("DotSegment"),
                                    optional=True,
                                ),
                            ),
                            Ref("SingleIdentifierGrammar"),
                        )
                    )
                )
            ),
            optional=True,
        ),
        Sequence(
            "EXTERNAL_ACCESS_INTEGRATIONS",
            Ref("EqualsSegment"),
            Bracketed(
                Delimited(
                    Sequence(
                        AnyNumberOf(
                            Sequence(
                                Ref("SingleIdentifierGrammar"),
                                Ref("DotSegment"),
                                optional=True,
                            )
                        ),
                        Ref("SingleIdentifierGrammar"),
                    )
                )
            ),
            optional=True,
        ),
        Sequence(
            "PACKAGES",
            Ref("EqualsSegment"),
            Bracketed(Delimited(Ref("QuotedLiteralSegment"), optional=True)),
            optional=True,
        ),
        Sequence(
            "HANDLER",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "TARGET_PATH",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "ARTIFACT_REPOSITORY",
            Ref("EqualsSegment"),
            OneOf(
                Ref("ObjectReferenceSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            optional=True,
        ),
        Sequence("EXECUTE", "AS", Ref("ProcedureCallerGrammar"), optional=True),
        optional=True,
    ),
    # Stored procedure arguments may declare a direction, unlike function
    # arguments.
    # https://docs.snowflake.com/en/sql-reference/sql/create-procedure
    ProcedureParameterGrammar=Sequence(
        OneOf(
            Ref("DatatypeSegment"),
            Sequence(
                Ref("ParameterNameSegment"),
                OneOf("IN", "INPUT", "OUT", "OUTPUT", optional=True),
                Ref("DatatypeSegment"),
            ),
        ),
        Sequence(
            "DEFAULT",
            Ref("ExpressionSegment"),
            optional=True,
        ),
    ),
    # EXECUTE AS { CALLER | OWNER | RESTRICTED CALLER }
    ProcedureCallerGrammar=OneOf(
        "CALLER",
        "OWNER",
        Sequence("RESTRICTED", "CALLER"),
    ),
    # Data governance clauses which are shared between the CREATE and ALTER
    # statements of tables, views, materialized views and dynamic tables.
    # https://docs.snowflake.com/en/sql-reference/sql/create-table
    ProjectionPolicyGrammar=Sequence(
        Ref.keyword("WITH", optional=True),
        "PROJECTION",
        "POLICY",
        Ref("ObjectReferenceSegment"),
    ),
    AggregationPolicyGrammar=Sequence(
        Ref.keyword("WITH", optional=True),
        "AGGREGATION",
        "POLICY",
        Ref("ObjectReferenceSegment"),
        Sequence(
            "ENTITY",
            "KEY",
            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
            optional=True,
        ),
    ),
    JoinPolicyGrammar=Sequence(
        Ref.keyword("WITH", optional=True),
        "JOIN",
        "POLICY",
        Ref("ObjectReferenceSegment"),
        Sequence(
            "ALLOWED",
            "JOIN",
            "KEYS",
            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
            optional=True,
        ),
    ),
    StorageLifecyclePolicyGrammar=Sequence(
        Ref.keyword("WITH", optional=True),
        "STORAGE",
        "LIFECYCLE",
        "POLICY",
        Ref("ObjectReferenceSegment"),
        "ON",
        Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
    ),
    # WITH CONTACT ( <purpose> = <contact_name> [ , ... ] ), as accepted by the
    # CREATE statements. The ALTER statements use the unbracketed form.
    ContactBracketedGrammar=Sequence(
        "WITH",
        "CONTACT",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("PurposeGrammar"),
                    Ref("EqualsSegment"),
                    Ref("ObjectReferenceSegment"),
                )
            )
        ),
    ),
    CopyTagsGrammar=Sequence("COPY", "TAGS"),
    TagAllowedValuesGrammar=Sequence(
        "ALLOWED_VALUES",
        Delimited(Ref("QuotedLiteralSegment")),
    ),
    TagPropagationGrammar=Sequence(
        "PROPAGATE",
        Ref("EqualsSegment"),
        OneOf("ON_DEPENDENCY_AND_DATA_MOVEMENT", "ON_DEPENDENCY", "ON_DATA_MOVEMENT"),
        Sequence(
            "ON_CONFLICT",
            Ref("EqualsSegment"),
            OneOf("ALLOWED_VALUES_SEQUENCE", "MERGE", Ref("QuotedLiteralSegment")),
            optional=True,
        ),
    ),
    # The SET/UNSET actions those policies share between the ALTER
    # statements of tables, views and dynamic tables.
    AggregationPolicyActionGrammar=OneOf(
        Sequence(
            "SET",
            "AGGREGATION",
            "POLICY",
            Ref("ObjectReferenceSegment"),
            Sequence(
                "ENTITY",
                "KEY",
                Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                optional=True,
            ),
            Ref.keyword("FORCE", optional=True),
        ),
        Sequence("UNSET", "AGGREGATION", "POLICY"),
    ),
    JoinPolicyActionGrammar=OneOf(
        Sequence(
            "SET",
            "JOIN",
            "POLICY",
            Ref("ObjectReferenceSegment"),
            Ref.keyword("FORCE", optional=True),
        ),
        Sequence("UNSET", "JOIN", "POLICY"),
    ),
    # Column level masking and projection policy actions.
    MaskingPolicyActionGrammar=OneOf(
        Sequence(
            "SET",
            Ref("MaskingPolicyGrammar"),
            Ref.keyword("FORCE", optional=True),
        ),
        Sequence("UNSET", "MASKING", "POLICY"),
    ),
    ProjectionPolicyActionGrammar=OneOf(
        Sequence(
            "SET",
            "PROJECTION",
            "POLICY",
            Ref("ObjectReferenceSegment"),
            Ref.keyword("FORCE", optional=True),
        ),
        Sequence("UNSET", "PROJECTION", "POLICY"),
    ),
    # SET MASKING POLICY <name> [ USING ( <col_name> [ , ... ] ) ], as used
    # by the column level governance actions of ALTER statements. The USING
    # clause takes column references per the documentation.
    # https://docs.snowflake.com/en/sql-reference/sql/alter-table-column
    MaskingPolicyGrammar=Sequence(
        "MASKING",
        "POLICY",
        Ref("FunctionNameSegment"),
        Sequence(
            "USING",
            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
            optional=True,
        ),
    ),
)

snowflake_dialect.replace(
    NakedIdentifierSegment=SegmentGenerator(
        # Generate the anti template from the set of reserved keywords
        lambda dialect: RegexParser(
            # See https://docs.snowflake.com/en/sql-reference/identifiers-syntax.html
            r"[a-zA-Z_][a-zA-Z0-9_$]*",
            IdentifierSegment,
            type="naked_identifier",
            anti_template=r"^("
            + r"|".join(sorted(dialect.sets("reserved_keywords")))
            + r")$",
            casefold=str.upper,
        )
    ),
    LiteralGrammar=ansi_dialect.get_grammar("LiteralGrammar").copy(
        insert=[
            Ref("ReferencedVariableNameSegment"),
            # Snowflake Scripting bind variables, e.g. :my_variable. These are
            # usable wherever a literal value is expected (VALUES lists, WHERE
            # clauses, etc.).
            # https://docs.snowflake.com/en/developer-guide/snowflake-scripting/variables#using-a-variable-in-a-sql-statement-binding
            Ref("BindVariableSegment"),
        ]
    ),
    AccessorGrammar=AnyNumberOf(
        Ref("ArrayAccessorSegment"),
        # Add in semi structured expressions
        Ref("SemiStructuredAccessorSegment"),
    ),
    PreTableFunctionKeywordsGrammar=OneOf(Ref("LateralKeywordSegment")),
    FunctionContentsExpressionGrammar=OneOf(
        Ref("NamedParameterExpressionSegment"),
        Ref("ReferencedVariableNameSegment"),
        Ref("LambdaExpressionSegment"),
        Sequence(
            Ref("ExpressionSegment"),
            Sequence(OneOf("IGNORE", "RESPECT"), "NULLS", optional=True),
        ),
    ),
    JoinLikeClauseGrammar=Sequence(
        AnySetOf(
            Ref("MatchRecognizeClauseSegment"),
            Ref("ChangesClauseSegment"),
            Ref("ConnectByClauseSegment"),
            Ref("FromAtExpressionSegment"),
            Ref("FromBeforeExpressionSegment"),
            Ref("FromPivotExpressionSegment"),
            AnyNumberOf(Ref("FromUnpivotExpressionSegment")),
            Ref("SamplingExpressionSegment"),
            min_times=1,
        ),
        Ref("AliasExpressionSegment", optional=True),
    ),
    # Snowflake supports DIRECTED joins for enforcing join order.
    # https://docs.snowflake.com/en/sql-reference/constructs/join
    JoinKeywordsGrammar=Sequence(
        Ref.keyword("DIRECTED", optional=True),
        "JOIN",
    ),
    SingleIdentifierGrammar=OneOf(
        Ref("NakedIdentifierSegment"),
        Ref("QuotedIdentifierSegment"),
        Ref("ColumnIndexIdentifierSegment"),
        Ref("ReferencedVariableNameSegment"),
        Ref("StagePath"),
        Sequence(
            "IDENTIFIER",
            Bracketed(
                OneOf(
                    Ref("SingleQuotedIdentifierSegment"),
                    Ref("ReferencedVariableNameSegment"),
                    Ref("BindVariableSegment"),
                ),
            ),
        ),
    ),
    PostFunctionGrammar=Sequence(
        Ref("WithinGroupClauseSegment", optional=True),
        Sequence(OneOf("IGNORE", "RESPECT"), "NULLS", optional=True),
        Ref("OverClauseSegment", optional=True),
    ),
    TemporaryGrammar=Sequence(
        OneOf("LOCAL", "GLOBAL", optional=True),
        OneOf("TEMP", "TEMPORARY", optional=True),
        Sequence("VOLATILE", optional=True),
        optional=True,
    ),
    BaseExpressionElementGrammar=ansi_dialect.get_grammar(
        "BaseExpressionElementGrammar"
    )
    .copy(
        insert=[
            # Allow use of CONNECT_BY_ROOT pseudo-columns.
            # https://docs.snowflake.com/en/sql-reference/constructs/connect-by.html#:~:text=Snowflake%20supports%20the%20CONNECT_BY_ROOT,the%20Examples%20section%20below.
            Sequence("CONNECT_BY_ROOT", Ref("ColumnReferenceSegment")),
            Sequence("PRIOR", Ref("ColumnReferenceSegment")),
        ],
        before=Ref("LiteralGrammar"),
    )
    .copy(
        insert=[
            Ref("SnowflakeVariableNameSegment"),
        ],
        before=Ref("LiteralGrammar"),
    ),
    QuotedLiteralSegment=OneOf(
        # https://docs.snowflake.com/en/sql-reference/data-types-text.html#string-constants
        TypedParser(
            "single_quote",
            LiteralSegment,
            type="quoted_literal",
        ),
        TypedParser(
            "dollar_quote",
            LiteralSegment,
            type="quoted_literal",
        ),
    ),
    LikeGrammar=OneOf(
        # https://docs.snowflake.com/en/sql-reference/functions/like.html
        Sequence("LIKE", OneOf("ALL", "ANY", optional=True)),
        "RLIKE",
        Sequence("ILIKE", Ref.keyword("ANY", optional=True)),
        "REGEXP",
    ),
    SelectClauseTerminatorGrammar=OneOf(
        "INTO",
        Ref(
            "FromKeywordSegment",
            exclude=is_distinct_from_lookbehind,
        ),
        "WHERE",
        Sequence("ORDER", "BY"),
        Ref("LimitClauseSegment"),
        Ref("SetOperatorSegment"),
    ),
    FromClauseTerminatorGrammar=OneOf(
        "WHERE",
        Ref("LimitClauseSegment"),
        Sequence("GROUP", "BY"),
        Sequence("ORDER", "BY"),
        "HAVING",
        "QUALIFY",
        "WINDOW",
        Ref("SetOperatorSegment"),
        Ref("WithNoSchemaBindingClauseSegment"),
        Ref("WithDataClauseSegment"),
    ),
    WhereClauseTerminatorGrammar=OneOf(
        Ref("LimitClauseSegment"),
        Sequence("GROUP", "BY"),
        Sequence("ORDER", "BY"),
        "HAVING",
        "QUALIFY",
        "WINDOW",
        "OVERLAPS",
    ),
    OrderByClauseTerminators=OneOf(
        Ref("LimitClauseSegment"),
        "HAVING",
        "QUALIFY",
        # For window functions
        "WINDOW",
        Ref("FrameClauseUnitGrammar"),
        "SEPARATOR",
        "MEASURES",
    ),
    TrimParametersGrammar=Nothing(),
    GroupByClauseTerminatorGrammar=OneOf(
        "ORDER", Ref("LimitClauseSegment"), "HAVING", "QUALIFY", "WINDOW"
    ),
    HavingClauseTerminatorGrammar=OneOf(
        Sequence("ORDER", "BY"),
        Ref("LimitClauseSegment"),
        "QUALIFY",
        "WINDOW",
    ),
    NonStandardJoinTypeKeywordsGrammar=OneOf("ASOF"),
    UnconditionalJoinKeywordsGrammar=OneOf(
        Ref("NaturalJoinKeywordsGrammar"),
        Ref("UnconditionalCrossJoinKeywordsGrammar"),
        Ref("HorizontalJoinKeywordsGrammar"),
        Ref("NonStandardJoinTypeKeywordsGrammar"),
    ),
    FunctionParameterGrammar=Sequence(
        OneOf(
            Ref("DatatypeSegment"),
            Sequence(Ref("ParameterNameSegment"), Ref("DatatypeSegment")),
        ),
        Sequence(
            "DEFAULT",
            Ref("ExpressionSegment"),
            optional=True,
        ),
    ),
    CollateGrammar=Sequence("COLLATE", Ref("CollationReferenceSegment")),
    DatatypeIdentifierSegment=SegmentGenerator(
        lambda dialect: MultiStringParser(
            [
                # https://docs.snowflake.com/en/sql-reference-data-types
                # Numeric data types
                "NUMBER",
                "DECIMAL",
                "NUMERIC",
                "INT",
                "INTEGER",
                "BIGINT",
                "SMALLINT",
                "TINYINT",
                "BYTEINT",
                "FLOAT",
                "FLOAT4",
                "FLOAT8",
                "DOUBLE",
                "DOUBLE PRECISION",
                "REAL",
                "DECFLOAT",
                # String & binary data types
                "VARCHAR",
                "CHAR",
                "CHARACTER",
                "STRING",
                "TEXT",
                "BINARY",
                "VARBINARY",
                # Logical data types
                "BOOLEAN",
                # Date & time data types
                "DATE",
                "DATETIME",
                "TIME",
                "TIMESTAMP",
                "TIMESTAMP_LTZ",
                "TIMESTAMP_NTZ",
                "TIMESTAMP_TZ",
                # Semi-structured data types
                "VARIANT",
                "OBJECT",
                "ARRAY",
                # Structured data types	ARRAY
                "OBJECT",
                "MAP",
                # Unstructured data types
                "FILE",
                # Geospatial data types
                "GEOGRAPHY",
                "GEOMETRY",
                # UUID data type
                "UUID",
                # IP address data type
                # https://docs.snowflake.com/en/sql-reference/data-types-ipaddress
                "IPADDRESS",
                # Vector data types
                "VECTOR",
                # Scriptiong data types
                # https://docs.snowflake.com/en/developer-guide/snowflake-scripting/variables
                "RESULTSET",
                "CURSOR",
                "EXCEPTION",
            ],
            CodeSegment,
            type="data_type_identifier",
        )
    ),
)

# Add all Snowflake keywords
snowflake_dialect.sets("unreserved_keywords").clear()
snowflake_dialect.update_keywords_set_from_multiline_string(
    "unreserved_keywords", snowflake_unreserved_keywords
)

snowflake_dialect.sets("reserved_keywords").clear()
snowflake_dialect.update_keywords_set_from_multiline_string(
    "reserved_keywords", snowflake_reserved_keywords
)

# Add datetime units and their aliases from
# https://docs.snowflake.com/en/sql-reference/functions-date-time.html#label-supported-date-time-parts
snowflake_dialect.sets("datetime_units").clear()
snowflake_dialect.sets("datetime_units").update(
    [
        "YEAR",
        "Y",
        "YY",
        "YYY",
        "YYYY",
        "YR",
        "YEARS",
        "YRS",
        "MONTH",
        "MM",
        "MON",
        "MONS",
        "MONTHS",
        "DAY",
        "D",
        "DD",
        "DAYS",
        "DAYOFMONTH",
        "DAYOFWEEK",
        "WEEKDAY",
        "DOW",
        "DW",
        "DAYOFWEEKISO",
        "WEEKDAY_ISO",
        "DOW_ISO",
        "DW_ISO",
        "DAYOFYEAR",
        "YEARDAY",
        "DOY",
        "DY",
        "WEEK",
        "W",
        "WK",
        "WEEKOFYEAR",
        "WOY",
        "WY",
        "WEEKISO",
        "WEEK_ISO",
        "WEEKOFYEARISO",
        "WEEKOFYEAR_ISO",
        "QUARTER",
        "Q",
        "QTR",
        "QTRS",
        "QUARTERS",
        "YEAROFWEEK",
        "YEAROFWEEKISO",
        "HOUR",
        "H",
        "HH",
        "HR",
        "HOURS",
        "HRS",
        "MINUTE",
        "M",
        "MI",
        "MIN",
        "MINUTES",
        "MINS",
        "SECOND",
        "S",
        "SEC",
        "SECONDS",
        "SECS",
        "MILLISECOND",
        "MS",
        "MSEC",
        "MILLISECONDS",
        "MICROSECOND",
        "US",
        "USEC",
        "MICROSECONDS",
        "NANOSECOND",
        "NS",
        "NSEC",
        "NANOSEC",
        "NSECOND",
        "NANOSECONDS",
        "NANOSECS",
        "NSECONDS",
        "EPOCH_SECOND",
        "EPOCH",
        "EPOCH_SECONDS",
        "EPOCH_MILLISECOND",
        "EPOCH_MILLISECONDS",
        "EPOCH_MICROSECOND",
        "EPOCH_MICROSECONDS",
        "EPOCH_NANOSECOND",
        "EPOCH_NANOSECONDS",
        "TIMEZONE_HOUR",
        "TZH",
        "TIMEZONE_MINUTE",
        "TZM",
    ]
)


class FunctionNameSegment(ansi.FunctionNameSegment):
    """Function name, including any prefix bits, e.g. project or schema.

    Overriding FunctionNameSegment to support Snowflake's IDENTIFIER pseudo-function.
    """

    type = "function_name"
    match_grammar: Matchable = Sequence(
        # Project name, schema identifier, etc.
        AnyNumberOf(
            Sequence(
                Ref("SingleIdentifierGrammar"),
                Ref("DotSegment"),
            ),
            terminators=[Ref("BracketedSegment")],
        ),
        # Base function name
        OneOf(
            Ref("FunctionNameIdentifierSegment"),
            Ref("QuotedIdentifierSegment"),
            Ref("SystemFunctionName"),
            # Snowflake's IDENTIFIER pseudo-function
            # https://docs.snowflake.com/en/sql-reference/identifier-literal.html
            Sequence(
                "IDENTIFIER",
                Bracketed(
                    OneOf(
                        Ref("SingleQuotedIdentifierSegment"),
                        Ref("ReferencedVariableNameSegment"),
                    ),
                ),
            ),
        ),
        allow_gaps=False,
    )


class FirstDatePartFunctionNameSegment(BaseSegment):
    """Unqualified built-ins with a date unit in the first argument.

    https://docs.snowflake.com/en/sql-reference/functions-date-time
    """

    type = "function_name"
    match_grammar = MultiStringParser(
        [
            "DATEADD",
            "TIMEADD",
            "TIMESTAMPADD",
            "DATEDIFF",
            "TIMEDIFF",
            "TIMESTAMPDIFF",
            "DATE_TRUNC",
            "DATE_PART",
            "EXTRACT",
        ],
        CodeSegment,
        type="function_name_identifier",
    )


class FirstDatePartFunctionContentsSegment(BaseSegment):
    """Recognize only the leading date unit, including extraction's FROM form."""

    type = "function_contents"
    match_grammar = Bracketed(
        OneOf(Ref("DatetimeUnitSegment"), Ref("FunctionContentsExpressionGrammar")),
        OneOf(
            Sequence(Ref("CommaSegment"), Ref("FunctionContentsGrammar")),
            Sequence("FROM", Ref("ExpressionSegment")),
        ),
    )


class SecondDatePartFunctionNameSegment(BaseSegment):
    """Built-ins with a date unit in the second argument."""

    type = "function_name"
    match_grammar = MultiStringParser(
        ["LAST_DAY", "TRUNC", "TRUNCATE"],
        CodeSegment,
        type="function_name_identifier",
    )


class SecondDatePartFunctionContentsSegment(BaseSegment):
    """An expression followed by an optional date unit.

    https://docs.snowflake.com/en/sql-reference/functions/last_day
    https://docs.snowflake.com/en/sql-reference/functions/trunc2

    TRUNC/TRUNCATE also accept a numeric scale expression in the second slot.
    Without type information, retain their existing date-part interpretation of
    bare unit words in that slot; other scale expressions use expression grammar.
    """

    type = "function_contents"
    match_grammar = Bracketed(
        Ref("FunctionContentsExpressionGrammar"),
        Sequence(
            Ref("CommaSegment"),
            OneOf(Ref("DatetimeUnitSegment"), Ref("FunctionContentsExpressionGrammar")),
            optional=True,
        ),
    )


class FunctionSegment(ansi.FunctionSegment):
    """Dispatch bare date units by function and argument position.

    Generic, quoted and qualified function names retain expression arguments.
    """

    match_grammar = ansi.FunctionSegment.match_grammar.copy(
        insert=[
            Sequence(
                Ref("FirstDatePartFunctionNameSegment"),
                Ref("FirstDatePartFunctionContentsSegment"),
                Ref("PostFunctionGrammar", optional=True),
            ),
            Sequence(
                Ref("SecondDatePartFunctionNameSegment"),
                Ref("SecondDatePartFunctionContentsSegment"),
                Ref("PostFunctionGrammar", optional=True),
            ),
        ],
        at=0,
    )


class DatabaseRoleReferenceSegment(ansi.ObjectReferenceSegment):
    """Database role reference ([database_name.]rolename).

    See https://docs.snowflake.com/en/sql-reference/sql/create-database-role
    (the <name> item of the "Required parameters" section).
    """

    type = "database_role_reference"
    match_grammar: Matchable = OneOf(
        Sequence(
            Sequence(Ref("SingleIdentifierGrammar"), Ref("DotSegment"), optional=True),
            Ref("SingleIdentifierGrammar"),
        ),
    )


class ApplicationRoleReferenceSegment(ansi.ObjectReferenceSegment):
    """Application role reference ([application_name.]rolename).

    See https://docs.snowflake.com/en/sql-reference/sql/grant-application-role
    """

    type = "application_role_reference"
    match_grammar: Matchable = Sequence(
        Sequence(Ref("SingleIdentifierGrammar"), Ref("DotSegment"), optional=True),
        Ref("SingleIdentifierGrammar"),
    )


class ExternalVolumeReferenceSegment(ansi.ObjectReferenceSegment):
    """External Volume reference."""

    type = "external_volume_reference"


class DropExternalVolumeStatementSegment(BaseSegment):
    """Drop External Volume Statement.

    As per https://docs.snowflake.com/en/sql-reference/sql/drop-external-volume
    """

    type = "drop_external_volume_statement"

    match_grammar = Sequence(
        "DROP",
        "EXTERNAL",
        "VOLUME",
        Ref("IfExistsGrammar", optional=True),
        Ref("ExternalVolumeReferenceSegment"),
    )


class CreateExternalVolumeStatementSegment(BaseSegment):
    """Create External Volume Statement.

    As per https://docs.snowflake.com/en/sql-reference/sql/create-external-volume
    """

    type = "create_external_volume_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "EXTERNAL",
        "VOLUME",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ExternalVolumeReferenceSegment"),
        "STORAGE_LOCATIONS",
        Ref("EqualsSegment"),
        Bracketed(
            Delimited(
                Bracketed(
                    "NAME",
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegment"),
                    AnySetOf(
                        Sequence(
                            "STORAGE_PROVIDER",
                            Ref("EqualsSegment"),
                            OneOf("S3", "AZURE", "GCS", Ref("QuotedLiteralSegment")),
                        ),
                        Sequence(
                            "STORAGE_AWS_ROLE_ARN",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "STORAGE_BASE_URL",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "STORAGE_AWS_EXTERNAL_ID",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "AZURE_TENANT_ID",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "ENCRYPTION",
                            Ref("EqualsSegment"),
                            Bracketed(
                                "TYPE",
                                Ref("EqualsSegment"),
                                OneOf(
                                    Ref("S3EncryptionOption"),
                                    Ref("GCSEncryptionOption"),
                                ),
                                Sequence(
                                    "KMS_KEY_ID",
                                    Ref("EqualsSegment"),
                                    Ref("QuotedLiteralSegment"),
                                    optional=True,
                                ),
                            ),
                        ),
                    ),
                )
            ),
        ),
        AnySetOf(
            Sequence(
                "ALLOW_WRITES", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")
            ),
            Ref("CommentEqualsClauseSegment"),
            optional=True,
        ),
    )


class AlterExternalVolumeStatementSegment(BaseSegment):
    """Alter External Volume Statement.

    As per https://docs.snowflake.com/en/sql-reference/sql/alter-external-volume
    """

    type = "alter_external_volume_statement"

    match_grammar = Sequence(
        "ALTER",
        "EXTERNAL",
        "VOLUME",
        Ref("IfExistsGrammar", optional=True),
        Ref("ExternalVolumeReferenceSegment"),
        OneOf(
            Sequence(
                "ADD",
                "STORAGE_LOCATION",
                Ref("EqualsSegment"),
                Bracketed(
                    "NAME",
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegment"),
                    AnySetOf(
                        Sequence(
                            "STORAGE_PROVIDER",
                            Ref("EqualsSegment"),
                            OneOf("S3", "AZURE", "GCS", Ref("QuotedLiteralSegment")),
                        ),
                        Sequence(
                            "STORAGE_AWS_ROLE_ARN",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "STORAGE_BASE_URL",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "STORAGE_AWS_EXTERNAL_ID",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "AZURE_TENANT_ID",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "ENCRYPTION",
                            Ref("EqualsSegment"),
                            Bracketed(
                                "TYPE",
                                Ref("EqualsSegment"),
                                OneOf(
                                    Ref("S3EncryptionOption"),
                                    Ref("GCSEncryptionOption"),
                                ),
                                Sequence(
                                    "KMS_KEY_ID",
                                    Ref("EqualsSegment"),
                                    Ref("QuotedLiteralSegment"),
                                    optional=True,
                                ),
                            ),
                        ),
                    ),
                ),
            ),
            Sequence(
                "REMOVE",
                "STORAGE_LOCATION",
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "SET",
                "ALLOW_WRITES",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
            Sequence(
                "SET",
                Ref("CommentEqualsClauseSegment"),
            ),
        ),
    )


class ConnectByClauseSegment(BaseSegment):
    """A `CONNECT BY` clause.

    https://docs.snowflake.com/en/sql-reference/constructs/connect-by.html
    """

    type = "connectby_clause"
    match_grammar = OneOf(
        Sequence(
            "START",
            "WITH",
            Ref("ExpressionSegment"),
            "CONNECT",
            "BY",
            Delimited(
                OptionallyBracketed(Ref("ExpressionSegment")),
            ),
        ),
        Sequence(
            "CONNECT",
            "BY",
            OptionallyBracketed(Ref("ExpressionSegment")),
            Sequence(
                "START",
                "WITH",
                Ref("ExpressionSegment"),
                optional=True,
            ),
        ),
    )


class CubeRollupClauseSegment(ansi.CubeRollupClauseSegment):
    """`CUBE` / `ROLLUP` clause within the `GROUP BY` clause.

    Snowflake treats CUBE and ROLLUP as keywords rather than as the
    function names the ANSI dialect uses, so that keyword capitalisation
    applies to them.

    https://docs.snowflake.com/en/sql-reference/constructs/group-by
    """

    match_grammar = Sequence(
        OneOf("CUBE", "ROLLUP"),
        Bracketed(
            Ref("GroupingExpressionList"),
        ),
    )


class GroupingSetsClauseSegment(ansi.GroupingSetsClauseSegment):
    """`GROUPING SETS` clause within the `GROUP BY` clause.

    Unlike the ANSI implementation, the elements of the list are matched
    one by one, so a CUBE / ROLLUP entry mixed with ordinary grouping
    expressions keeps its dedicated node instead of being swallowed into
    a single grouping expression list.

    https://docs.snowflake.com/en/sql-reference/constructs/group-by
    """

    match_grammar: Matchable = Sequence(
        "GROUPING",
        "SETS",
        Bracketed(
            Delimited(
                Ref("CubeRollupClauseSegment"),
                Ref("ColumnReferenceSegment"),
                Ref("NumericLiteralSegment"),
                Ref("ExpressionSegment"),
                Bracketed(),  # Allows an empty grouping set
            ),
        ),
    )


class GroupByClauseSegment(ansi.GroupByClauseSegment):
    """A `GROUP BY` clause like in `SELECT`.

    Snowflake supports GROUP BY ALL, and mixing CUBE, ROLLUP and
    GROUPING SETS with ordinary grouping expressions in one list.

    https://docs.snowflake.com/en/sql-reference/constructs/group-by
    """

    match_grammar: Matchable = Sequence(
        "GROUP",
        "BY",
        Indent,
        OneOf(
            "ALL",
            Ref("GroupByContentsGrammar"),
        ),
        Dedent,
    )


class ValuesClauseSegment(ansi.ValuesClauseSegment):
    """A `VALUES` clause like in `INSERT`."""

    match_grammar = Sequence(
        "VALUES",
        Indent,
        Delimited(
            Bracketed(
                Delimited(
                    # DEFAULT and NULL keywords used in
                    # INSERT INTO statement.
                    "DEFAULT",
                    "NULL",
                    Ref("ExpressionSegment"),
                ),
                parse_mode=ParseMode.GREEDY,
            ),
        ),
        Dedent,
    )


class InsertStatementSegment(BaseSegment):
    """An `INSERT` statement.

    https://docs.snowflake.com/en/sql-reference/sql/insert.html
    https://docs.snowflake.com/en/sql-reference/sql/insert-multi-table.html
    """

    type = "insert_statement"
    match_grammar = Sequence(
        "INSERT",
        Ref.keyword("OVERWRITE", optional=True),
        OneOf(
            # Single table INSERT INTO.
            Sequence(
                "INTO",
                Indent,
                Ref("TableReferenceSegment"),
                Ref("BracketedColumnReferenceListGrammar", optional=True),
                Dedent,
                Ref("SelectableGrammar"),
            ),
            # Unconditional multi-table INSERT INTO.
            Sequence(
                "ALL",
                AnyNumberOf(
                    Sequence(
                        "INTO",
                        Indent,
                        Ref("TableReferenceSegment"),
                        Ref("BracketedColumnReferenceListGrammar", optional=True),
                        Dedent,
                        Ref("ValuesClauseSegment", optional=True),
                    ),
                    min_times=1,
                ),
                Ref("SelectStatementSegment"),
            ),
            # Conditional multi-table INSERT INTO.
            Sequence(
                OneOf(
                    "FIRST",
                    "ALL",
                ),
                AnyNumberOf(
                    Sequence(
                        "WHEN",
                        Ref("ExpressionSegment"),
                        "THEN",
                        AnyNumberOf(
                            Sequence(
                                "INTO",
                                Indent,
                                Ref("TableReferenceSegment"),
                                Ref(
                                    "BracketedColumnReferenceListGrammar", optional=True
                                ),
                                Dedent,
                                Ref("ValuesClauseSegment", optional=True),
                            ),
                            min_times=1,
                        ),
                    ),
                    min_times=1,
                ),
                Sequence(
                    "ELSE",
                    "INTO",
                    Indent,
                    Ref("TableReferenceSegment"),
                    Ref("BracketedColumnReferenceListGrammar", optional=True),
                    Dedent,
                    Ref("ValuesClauseSegment", optional=True),
                    optional=True,
                ),
                Ref("SelectStatementSegment"),
            ),
        ),
    )


class FunctionDefinitionGrammar(ansi.FunctionDefinitionGrammar):
    """This is the body of a `CREATE FUNCTION AS` statement."""

    match_grammar = Sequence(
        "AS",
        Ref("QuotedLiteralSegment"),
        Sequence(
            "LANGUAGE",
            Ref("NakedIdentifierSegment"),
            optional=True,
        ),
    )


class StatementSegment(ansi.StatementSegment):
    """A generic segment, to any of its child subsegments."""

    match_grammar = (
        ansi.StatementSegment.match_grammar.copy(
            # NOTE: The Scripting Block segment must be tried before
            # we get to the transaction statement (from the ansi dialect)
            # because they both start with BEGIN.
            insert=[
                Ref("ScriptingBlockStatementSegment"),
            ],
            before=Ref("TransactionStatementSegment"),
        ).copy(
            insert=[
                Ref("DropDatabaseRoleStatementSegment"),
                Ref("DropApplicationRoleStatementSegment"),
            ],
            before=Ref("DropDatabaseStatementSegment"),
        )
    ).copy(
        insert=[
            Ref("AccessStatementSegment"),
            Ref("CreateStatementSegment"),
            Ref("DefineStatementSegment"),
            Ref("CreateDbtProjectStatementSegment"),
            Ref("AlterDbtProjectStatementSegment"),
            Ref("ExecuteDbtProjectStatementSegment"),
            Ref("CreateMcpServerStatementSegment"),
            Ref("CreateDcmProjectStatementSegment"),
            Ref("CreateTaskSegment"),
            Ref("CreateAlertSegment"),
            Ref("AlterAlertSegment"),
            Ref("CreateUserSegment"),
            Ref("CreateCloneStatementSegment"),
            Ref("CreateProcedureStatementSegment"),
            Ref("CallWithAnonymousProcedureSegment"),
            Ref("AlterProcedureStatementSegment"),
            Ref("ScriptingLetStatementSegment"),
            Ref("ScriptingDeclareStatementSegment"),
            Ref("ReturnStatementSegment"),
            Ref("ShowStatementSegment"),
            Ref("AlterAccountStatementSegment"),
            Ref("AlterUserStatementSegment"),
            Ref("AlterSessionStatementSegment"),
            Ref("AlterTaskStatementSegment"),
            Ref("SetAssignmentStatementSegment"),
            Ref("CallStoredProcedureSegment"),
            Ref("MergeStatementSegment"),
            Ref("CopyIntoTableStatementSegment"),
            Ref("CopyIntoLocationStatementSegment"),
            Ref("CopyFilesIntoLocationStatementSegment"),
            Ref("FormatTypeOptions"),
            Ref("AlterWarehouseStatementSegment"),
            Ref("AlterShareStatementSegment"),
            Ref("CreateExternalTableSegment"),
            Ref("AlterExternalTableStatementSegment"),
            Ref("CreateSchemaStatementSegment"),
            Ref("AlterSchemaStatementSegment"),
            Ref("CreateFunctionStatementSegment"),
            Ref("CreateDataMetricFunctionStatementSegment"),
            Ref("AttachDataMetricFunctionStatementSegment"),
            Ref("AlterFunctionStatementSegment"),
            Ref("CreateExternalFunctionStatementSegment"),
            Ref("CreateStageSegment"),
            Ref("DefineStageSegment"),
            Ref("DefinePipeSegment"),
            Ref("AlterStageSegment"),
            Ref("CreateStreamStatementSegment"),
            Ref("CreateStreamlitStatementSegment"),
            Ref("CreateNotebookStatementSegment"),
            Ref("CreateCortexSearchServiceStatementSegment"),
            Ref("AlterStreamStatementSegment"),
            Ref("AlterStreamlitStatementSegment"),
            Ref("AlterNotebookStatementSegment"),
            Ref("AlterCortexSearchServiceStatementSegment"),
            Ref("UnsetStatementSegment"),
            Ref("UndropStatementSegment"),
            Ref("CommentStatementSegment"),
            Ref("CallStatementSegment"),
            Ref("AlterViewStatementSegment"),
            Ref("AlterMaterializedViewStatementSegment"),
            Ref("DropProcedureStatementSegment"),
            Ref("DropExternalTableStatementSegment"),
            Ref("DropMaterializedViewStatementSegment"),
            Ref("DropObjectStatementSegment"),
            Ref("CreateFileFormatSegment"),
            Ref("AlterFileFormatSegment"),
            Ref("AlterPipeSegment"),
            Ref("ListStatementSegment"),
            Ref("GetStatementSegment"),
            Ref("PutStatementSegment"),
            Ref("RemoveStatementSegment"),
            Ref("CreateDatabaseStatementSegment"),
            Ref("CreateDatabaseRoleStatementSegment"),
            Ref("CreateApplicationRoleStatementSegment"),
            Ref("AlterRoleStatementSegment"),
            Ref("AlterDatabaseRoleStatementSegment"),
            Ref("AlterApplicationRoleStatementSegment"),
            Ref("AlterStorageIntegrationSegment"),
            Ref("ExecuteImmediateClauseSegment"),
            Ref("ExecuteTaskClauseSegment"),
            Ref("ExecuteNotebookStatementSegment"),
            Ref("ExecuteAlertStatementSegment"),
            Ref("CreateResourceMonitorStatementSegment"),
            Ref("AlterResourceMonitorStatementSegment"),
            Ref("CreateSequenceStatementSegment"),
            Ref("AlterSequenceStatementSegment"),
            Ref("AlterDatabaseSegment"),
            Ref("AlterMaskingPolicySegment"),
            Ref("AlterNetworkPolicyStatementSegment"),
            Ref("CreateExternalVolumeStatementSegment"),
            Ref("DropExternalVolumeStatementSegment"),
            Ref("AlterExternalVolumeStatementSegment"),
            Ref("CreateGitRepositoryStatementSegment"),
            Ref("AlterGitRepositoryStatementSegment"),
            Ref("ForInLoopSegment"),
            Ref("ScriptingWhileLoopSegment"),
            Ref("ScriptingLoopSegment"),
            Ref("ScriptingRepeatLoopSegment"),
            Ref("ScriptingBreakStatementSegment"),
            Ref("ScriptingCaseStatementSegment"),
            Ref("CreateEventTableStatementSegment"),
            Ref("CreatePasswordPolicyStatementSegment"),
            Ref("AlterPasswordPolicyStatementSegment"),
            Ref("DropPasswordPolicyStatementSegment"),
            Ref("CreateRowAccessPolicyStatementSegment"),
            Ref("AlterRowAccessPolicyStatmentSegment"),
            Ref("CreateAggregationPolicyStatementSegment"),
            Ref("AlterAggregationPolicyStatementSegment"),
            Ref("CreateProjectionPolicyStatementSegment"),
            Ref("AlterProjectionPolicyStatementSegment"),
            Ref("CreateStorageLifecyclePolicyStatementSegment"),
            Ref("AlterStorageLifecyclePolicyStatementSegment"),
            Ref("CreateSessionPolicyStatementSegment"),
            Ref("AlterSessionPolicyStatementSegment"),
            Ref("AlterTagStatementSegment"),
            Ref("ExceptionBlockStatementSegment"),
            Ref("AlterDynamicTableStatementSegment"),
            Ref("DropDynamicTableSegment"),
            Ref("DropIcebergTableStatementSegment"),
            Ref("CreateAuthenticationPolicySegment"),
            Ref("DropResourceMonitorStatementSegment"),
            Ref("CreateSecretStatementSegment"),
            Ref("AlterSecretStatementSegment"),
            Ref("AlterNetworkRuleStatementSegment"),
            Ref("CreateComputePoolStatementSegment"),
            Ref("AlterComputePoolStatementSegment"),
            Ref("CreateExternalAccessIntegrationStatementSegment"),
            Ref("AlterExternalAccessIntegrationStatementSegment"),
            Ref("CreateImageRepositoryStatementSegment"),
            Ref("AlterImageRepositoryStatementSegment"),
            Ref("ScriptingIfStatementSegment"),
            Ref("ScriptingRaiseStatementSegment"),
        ],
        remove=[
            Ref("CreateIndexStatementSegment"),
            Ref("DropIndexStatementSegment"),
            # Snowflake has no CREATE/DROP CAST or triggers. The inherited
            # grammars also reference keywords (CONSTRUCTOR, REFERENCING, ...)
            # that this dialect never registers, so reaching them raised an
            # internal RuntimeError instead of parsing.
            Ref("CreateCastStatementSegment"),
            Ref("DropCastStatementSegment"),
            Ref("CreateTriggerStatementSegment"),
            Ref("DropTriggerStatementSegment"),
        ],
    )


class SetAssignmentStatementSegment(BaseSegment):
    """A `SET` statement.

    https://docs.snowflake.com/en/sql-reference/sql/set.html
    """

    type = "set_statement"

    match_grammar = OneOf(
        Sequence(
            "SET",
            Ref("LocalVariableNameSegment"),
            Ref("EqualsSegment"),
            Ref("ExpressionSegment"),
        ),
        Sequence(
            "SET",
            Bracketed(Delimited(Ref("LocalVariableNameSegment"))),
            Ref("EqualsSegment"),
            OneOf(
                Bracketed(
                    Delimited(
                        Ref("ExpressionSegment"),
                    ),
                ),
                Ref("ExpressionSegment"),
            ),
        ),
    )


class CallStoredProcedureSegment(BaseSegment):
    """This is a CALL statement used to execute a stored procedure.

    https://docs.snowflake.com/en/sql-reference/sql/call.html
    """

    type = "call_segment"

    match_grammar = Sequence(
        "CALL",
        Ref("FunctionSegment"),
    )


class WithinGroupClauseSegment(BaseSegment):
    """An WITHIN GROUP clause for window functions.

    https://docs.snowflake.com/en/sql-reference/functions/listagg.html.
    https://docs.snowflake.com/en/sql-reference/functions/array_agg.html.
    """

    type = "withingroup_clause"

    match_grammar = Sequence(
        "WITHIN",
        "GROUP",
        Bracketed(
            Ref("OrderByClauseSegment", optional=True), parse_mode=ParseMode.GREEDY
        ),
    )


class FromExpressionElementSegment(ansi.FromExpressionElementSegment):
    """A table expression.

    https://docs.snowflake.com/en/sql-reference/constructs/from
    """

    type = "from_expression_element"
    match_grammar = Sequence(
        Ref("PreTableFunctionKeywordsGrammar", optional=True),
        OptionallyBracketed(Ref("TableExpressionSegment")),
        OneOf(
            Ref("FromAtExpressionSegment"),
            Ref("FromBeforeExpressionSegment"),
            optional=True,
        ),
        Ref(
            "AliasExpressionSegment",
            exclude=OneOf(
                Ref("FromClauseTerminatorGrammar"),
                Ref("SamplingExpressionSegment"),
                Ref("ChangesClauseSegment"),
                Ref("JoinLikeClauseGrammar"),
                "CROSS",
            ),
            optional=True,
        ),
        # https://cloud.google.com/bigquery/docs/reference/standard-sql/arrays#flattening_arrays
        Sequence("WITH", "OFFSET", Ref("AliasExpressionSegment"), optional=True),
        Ref("SamplingExpressionSegment", optional=True),
        Ref("PostTableExpressionGrammar", optional=True),
    )


class MatchConditionSegment(ansi.MatchConditionSegment):
    """A match condition for an ASOF join."""

    type = "match_condition"

    match_grammar = Sequence("MATCH_CONDITION", Bracketed(Ref("ExpressionSegment")))


class PatternSegment(BaseSegment):
    """A `PATTERN` expression.

    https://docs.snowflake.com/en/sql-reference/constructs/match_recognize.html
    """

    type = "pattern_expression"
    match_grammar = Sequence(
        # https://docs.snowflake.com/en/sql-reference/constructs/match_recognize.html#pattern-specifying-the-pattern-to-match
        Ref("CaretSegment", optional=True),
        Ref("PatternAlternativesGrammar"),
        Ref("DollarSegment", optional=True),
    )


class MatchRecognizeClauseSegment(BaseSegment):
    """A `MATCH_RECOGNIZE` clause.

    https://docs.snowflake.com/en/sql-reference/constructs/match_recognize.html
    """

    type = "match_recognize_clause"
    match_grammar = Sequence(
        "MATCH_RECOGNIZE",
        Bracketed(
            Ref("PartitionClauseSegment", optional=True),
            Ref("OrderByClauseSegment", optional=True),
            Sequence(
                "MEASURES",
                Delimited(
                    Sequence(
                        # The edges of the window frame can be specified
                        # by using either RUNNING or FINAL semantics.
                        # https://docs.snowflake.com/en/sql-reference/constructs/match_recognize.html#expressions-in-define-and-measures-clauses
                        OneOf(
                            "FINAL",
                            "RUNNING",
                            optional=True,
                        ),
                        Ref("ExpressionSegment"),
                        Ref("AliasExpressionSegment"),
                    ),
                ),
                optional=True,
            ),
            OneOf(
                Sequence(
                    "ONE",
                    "ROW",
                    "PER",
                    "MATCH",
                ),
                Sequence(
                    "ALL",
                    "ROWS",
                    "PER",
                    "MATCH",
                    OneOf(
                        Sequence(
                            "SHOW",
                            "EMPTY",
                            "MATCHES",
                        ),
                        Sequence(
                            "OMIT",
                            "EMPTY",
                            "MATCHES",
                        ),
                        Sequence(
                            "WITH",
                            "UNMATCHED",
                            "ROWS",
                        ),
                        optional=True,
                    ),
                ),
                optional=True,
            ),
            Sequence(
                "AFTER",
                "MATCH",
                "SKIP",
                OneOf(
                    Sequence(
                        "PAST",
                        "LAST",
                        "ROW",
                    ),
                    Sequence(
                        "TO",
                        "NEXT",
                        "ROW",
                    ),
                    Sequence(
                        "TO",
                        OneOf("FIRST", "LAST", optional=True),
                        Ref("SingleIdentifierGrammar"),
                    ),
                ),
                optional=True,
            ),
            "PATTERN",
            Bracketed(
                Ref("PatternSegment"),
            ),
            "DEFINE",
            Delimited(
                Sequence(
                    Ref("SingleIdentifierGrammar"),
                    "AS",
                    Ref("ExpressionSegment"),
                ),
            ),
        ),
    )


class ChangesClauseSegment(BaseSegment):
    """A `CHANGES` clause.

    Two alternatives: the bounded form, where `INFORMATION` and the
    `AT`/`BEFORE` time bounds are required, and the unbounded form
    (`CHANGES()` or `CHANGES(INFORMATION => ...)` with no time bounds),
    which the grammar accepts everywhere as a syntactic superset —
    Snowflake only allows it inside custom incremental dynamic tables,
    where the change interval is bound automatically, and enforces that
    restriction itself.

    https://docs.snowflake.com/en/sql-reference/constructs/changes.html
    https://docs.snowflake.com/en/user-guide/dynamic-tables/custom-incrementalization
    """

    type = "changes_clause"
    match_grammar = OneOf(
        # Bounded form: the standard CHANGES clause.
        Sequence(
            "CHANGES",
            Bracketed(
                "INFORMATION",
                Ref("ParameterAssignerSegment"),
                OneOf("DEFAULT", "APPEND_ONLY"),
                parse_mode=ParseMode.GREEDY,
            ),
            OneOf(
                Sequence(
                    "AT",
                    Bracketed(
                        OneOf("TIMESTAMP", "OFFSET", "STATEMENT", "STREAM"),
                        Ref("ParameterAssignerSegment"),
                        Ref("ExpressionSegment"),
                        parse_mode=ParseMode.GREEDY,
                    ),
                ),
                Sequence(
                    "BEFORE",
                    Bracketed(
                        "STATEMENT",
                        Ref("ParameterAssignerSegment"),
                        Ref("ExpressionSegment"),
                        parse_mode=ParseMode.GREEDY,
                    ),
                ),
            ),
            Sequence(
                "END",
                Bracketed(
                    OneOf("TIMESTAMP", "OFFSET", "STATEMENT", "STREAM"),
                    Ref("ParameterAssignerSegment"),
                    Ref("ExpressionSegment"),
                    parse_mode=ParseMode.GREEDY,
                ),
                optional=True,
            ),
        ),
        # Unbounded form: no time bounds. This must not be GREEDY, otherwise
        # a table named CHANGES followed by a column list (e.g.
        # `CREATE TABLE db.sch.CHANGES (col INT)`) matches this clause and
        # terminates the object reference early.
        Sequence(
            "CHANGES",
            Bracketed(
                Sequence(
                    "INFORMATION",
                    Ref("ParameterAssignerSegment"),
                    OneOf("DEFAULT", "APPEND_ONLY"),
                    optional=True,
                ),
            ),
        ),
    )


class FromAtExpressionSegment(BaseSegment):
    """An AT expression."""

    type = "from_at_expression"
    match_grammar = Sequence(
        "AT",
        Bracketed(
            OneOf("TIMESTAMP", "OFFSET", "STATEMENT", "STREAM"),
            Ref("ParameterAssignerSegment"),
            Ref("ExpressionSegment"),
        ),
    )


class FromBeforeExpressionSegment(BaseSegment):
    """A BEFORE expression."""

    type = "from_before_expression"
    match_grammar = Sequence(
        "BEFORE",
        Bracketed(
            OneOf("TIMESTAMP", "OFFSET", "STATEMENT", "STREAM"),
            Ref("ParameterAssignerSegment"),
            Ref("ExpressionSegment"),
            parse_mode=ParseMode.GREEDY,
        ),
    )


class FromPivotExpressionSegment(BaseSegment):
    """A PIVOT expression.

    https://docs.snowflake.com/en/sql-reference/constructs/pivot.html
    """

    type = "from_pivot_expression"
    match_grammar = Sequence(
        "PIVOT",
        Bracketed(
            Ref("FunctionSegment"),
            Ref("AliasExpressionSegment", optional=True),
            "FOR",
            Ref("SingleIdentifierGrammar"),
            "IN",
            Bracketed(
                OneOf(
                    Delimited(
                        Sequence(
                            Ref("LiteralGrammar"),
                            Ref("AliasExpressionSegment", optional=True),
                        )
                    ),
                    Sequence("ANY", Ref("OrderByClauseSegment", optional=True)),
                    Ref("SelectStatementSegment"),
                )
            ),
            Sequence(
                "DEFAULT", "ON", "NULL", Bracketed(Ref("LiteralGrammar")), optional=True
            ),
        ),
    )


class FromUnpivotExpressionSegment(BaseSegment):
    """An UNPIVOT expression.

    https://docs.snowflake.com/en/sql-reference/constructs/unpivot
    """

    type = "from_unpivot_expression"
    match_grammar = Sequence(
        "UNPIVOT",
        Sequence(OneOf("INCLUDE", "EXCLUDE"), "NULLS", optional=True),
        Bracketed(
            Ref("SingleIdentifierGrammar"),
            "FOR",
            Ref("SingleIdentifierGrammar"),
            "IN",
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("SingleIdentifierGrammar"),
                        Ref("AliasExpressionSegment", optional=True),
                    )
                )
            ),
        ),
    )


class SamplingExpressionSegment(ansi.SamplingExpressionSegment):
    """A sampling expression."""

    match_grammar = Sequence(
        OneOf("SAMPLE", "TABLESAMPLE"),
        OneOf("BERNOULLI", "ROW", "SYSTEM", "BLOCK", optional=True),
        Bracketed(
            OneOf(Ref("NumericLiteralSegment"), Ref("ReferencedVariableNameSegment")),
            Ref.keyword("ROWS", optional=True),
        ),
        Sequence(
            OneOf("REPEATABLE", "SEED"),
            Bracketed(Ref("NumericLiteralSegment")),
            optional=True,
        ),
    )


class NamedParameterExpressionSegment(BaseSegment):
    """A named argument expression.

    e.g. 'input => custom_fields'

    """

    type = "named_argument"
    match_grammar = Sequence(
        OneOf(
            Ref("NakedIdentifierSegment"),
            Ref("QuotedIdentifierSegment"),
        ),
        Ref("ParameterAssignerSegment"),
        OneOf(
            Ref("LiteralGrammar"),
            Ref("ColumnReferenceSegment"),
            Ref("ExpressionSegment"),
        ),
    )


class SemiStructuredAccessorSegment(BaseSegment):
    """A semi-structured data accessor segment.

    https://docs.snowflake.com/en/user-guide/semistructured-considerations.html
    """

    type = "semi_structured_expression"
    match_grammar = Sequence(
        OneOf(
            # If a field is already a VARIANT, this could
            # be initiated by a colon or a dot. This is particularly
            # useful when a field is an ARRAY of objects.
            Ref("DotSegment"),
            Ref("ColonSegment"),
        ),
        OneOf(
            Ref("NakedSemiStructuredElementSegment"),
            Ref("QuotedSemiStructuredElementSegment"),
        ),
        Ref("ArrayAccessorSegment", optional=True),
        AnyNumberOf(
            Sequence(
                OneOf(
                    # Can be delimited by dots or colons
                    Ref("DotSegment"),
                    Ref("ColonSegment"),
                ),
                OneOf(
                    Ref("NakedSemiStructuredElementSegment"),
                    Ref("QuotedSemiStructuredElementSegment"),
                ),
                allow_gaps=True,
            ),
            Ref("ArrayAccessorSegment", optional=True),
            allow_gaps=True,
        ),
        allow_gaps=True,
    )


class QualifyClauseSegment(BaseSegment):
    """A `QUALIFY` clause like in `SELECT`.

    https://docs.snowflake.com/en/sql-reference/constructs/qualify.html
    """

    type = "qualify_clause"
    match_grammar = Sequence(
        "QUALIFY",
        ImplicitIndent,
        OneOf(
            Bracketed(
                Ref("ExpressionSegment"),
            ),
            Ref("ExpressionSegment"),
        ),
        Dedent,
    )


class SelectStatementSegment(ansi.SelectStatementSegment):
    """A snowflake `SELECT` statement including optional Qualify.

    https://docs.snowflake.com/en/sql-reference/constructs/qualify.html
    """

    type = "select_statement"

    match_grammar = ansi.SelectStatementSegment.match_grammar.copy(
        insert=[Ref("QualifyClauseSegment", optional=True)],
        before=Ref("OrderByClauseSegment", optional=True),
    ).copy(
        insert=[Ref("IntoClauseSegment", optional=True)],
        before=Ref("FromClauseSegment", optional=True),
    )


class WildcardExpressionSegment(ansi.WildcardExpressionSegment):
    """An extension of the star expression for Snowflake."""

    match_grammar = ansi.WildcardExpressionSegment.match_grammar.copy(
        insert=[
            # Optional ILIKE, EXCLUDE, REPLACE or RENAME clause.
            # ILIKE and EXCLUDE are mutually exclusive.
            OneOf(
                Ref("IlikeClauseSegment"),
                Ref("ExcludeClauseSegment"),
                optional=True,
            ),
            Ref("ReplaceClauseSegment", optional=True),
            Ref("RenameClauseSegment", optional=True),
        ]
    )


class IlikeClauseSegment(BaseSegment):
    """A snowflake SELECT ILIKE clause.

    https://docs.snowflake.com/en/sql-reference/sql/select.html
    """

    type = "select_ilike_clause"
    match_grammar = Sequence(
        "ILIKE",
        Ref("QuotedLiteralSegment"),
    )


class ExcludeClauseSegment(BaseSegment):
    """A snowflake SELECT EXCLUDE clause.

    https://docs.snowflake.com/en/sql-reference/sql/select.html
    """

    type = "select_exclude_clause"
    match_grammar = Sequence(
        "EXCLUDE",
        OneOf(
            Bracketed(Delimited(Ref("SingleIdentifierGrammar"))),
            Ref("SingleIdentifierGrammar"),
        ),
    )


class RenameClauseSegment(BaseSegment):
    """A snowflake SELECT RENAME clause.

    https://docs.snowflake.com/en/sql-reference/sql/select.html
    """

    type = "select_rename_clause"
    match_grammar = Sequence(
        "RENAME",
        OneOf(
            Sequence(
                Ref("SingleIdentifierGrammar"),
                "AS",
                Ref("SingleIdentifierGrammar"),
            ),
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("SingleIdentifierGrammar"),
                        "AS",
                        Ref("SingleIdentifierGrammar"),
                    )
                )
            ),
        ),
    )


class ReplaceClauseSegment(BaseSegment):
    """A snowflake SELECT REPLACE clause.

    https://docs.snowflake.com/en/sql-reference/sql/select.html
    """

    type = "select_replace_clause"
    match_grammar = Sequence(
        "REPLACE",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("ExpressionSegment"),
                    "AS",
                    Ref("SingleIdentifierGrammar"),
                )
            )
        ),
    )


class SelectClauseModifierSegment(ansi.SelectClauseModifierSegment):
    """Things that come after SELECT but before the columns, specifically for Snowflake.

    https://docs.snowflake.com/en/sql-reference/constructs.html
    """

    match_grammar = Sequence(
        OneOf("DISTINCT", "ALL", optional=True),
        # TOP N is unique to Snowflake, and we can optionally add DISTINCT/ALL in front
        # of it.
        Sequence("TOP", Ref("NumericLiteralSegment"), optional=True),
    )


class AlterTableStatementSegment(ansi.AlterTableStatementSegment):
    """An `ALTER TABLE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-table.html
    If possible, please keep the order below the same as Snowflake's doc:
    """

    match_grammar: Matchable = Sequence(
        "ALTER",
        Ref.keyword("ICEBERG", optional=True),
        "TABLE",
        Ref("IfExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        OneOf(
            # Rename
            Sequence(
                "RENAME",
                "TO",
                Ref("TableReferenceSegment"),
            ),
            # Swap With
            Sequence(
                "SWAP",
                "WITH",
                Ref("TableReferenceSegment"),
            ),
            # searchOptimizationAction
            # N.B. Since SEARCH and OPTIMIZATION are unreserved keywords
            # we move this above AlterTableTableColumnActionSegment
            # in order to avoid matching these as columns.
            Ref("SearchOptimizationActionSegment"),
            Ref("AlterTableClusteringActionSegment"),
            Ref("AlterTableConstraintActionSegment"),
            # @TODO: extTableColumnAction
            # SET Table options
            # @TODO: Restrict the list of parameters supported per Snowflake doc.
            Sequence(
                Ref.keyword("SET"),
                Delimited(
                    OneOf(
                        # CONTACT <purpose> = <contact_name> [ , ... ]
                        Sequence(
                            "CONTACT",
                            Delimited(
                                Sequence(
                                    Ref("PurposeGrammar"),
                                    Ref("EqualsSegment"),
                                    Ref("ObjectReferenceSegment"),
                                ),
                            ),
                        ),
                        Sequence(
                            OneOf(
                                Ref("ParameterNameSegment"),
                                Ref.keyword("COMMENT"),
                            ),
                            Ref("EqualsSegment", optional=True),
                            OneOf(
                                Ref("LiteralGrammar"),
                                Ref("NakedIdentifierSegment"),
                                Ref("QuotedLiteralSegment"),
                            ),
                        ),
                    ),
                ),
            ),
            # @TODO: add more constraint actions
            Sequence(
                "DROP",
                Ref("PrimaryKeyGrammar"),
            ),
            Sequence(
                "ADD",
                Ref("PrimaryKeyGrammar"),
                Bracketed(Delimited(Ref("ColumnReferenceSegment"), optional=True)),
            ),
            Ref("DataMetricFunctionActionSegment"),
            Ref("AlterTableTableColumnActionSegment"),
            # UNSET Table options
            Sequence(
                Ref.keyword("UNSET"),
                Delimited(
                    OneOf(
                        Ref("ParameterNameSegment"),
                        Ref.keyword("COMMENT"),
                    ),
                ),
            ),
            Ref("DataGovernancePolicyTagActionSegment"),
        ),
    )


class DataGovernancePolicyTagActionSegment(BaseSegment):
    """The dataGovnPolicyTagAction segment for alter table parsing."""

    type = "data_governance_policy_tag_action_segment"

    match_grammar = OneOf(
        Sequence(
            "SET",
            Ref("TagEqualsSegment"),
        ),
        Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
        Sequence(
            "ADD",
            "ROW",
            "ACCESS",
            "POLICY",
            Ref("ObjectReferenceSegment"),
            "ON",
            Bracketed(
                Delimited(
                    Ref("ObjectReferenceSegment"),
                ),
            ),
        ),
        Sequence(
            "DROP",
            "ROW",
            "ACCESS",
            "POLICY",
            Ref("ObjectReferenceSegment"),
            Sequence(
                Ref("CommaSegment"),
                "ADD",
                "ROW",
                "ACCESS",
                "POLICY",
                Ref("ObjectReferenceSegment"),
                "ON",
                Bracketed(
                    Delimited(
                        Ref("ObjectReferenceSegment"),
                    ),
                ),
                optional=True,
            ),
        ),
        Sequence(
            "DROP",
            "ALL",
            "ROW",
            "ACCESS",
            "POLICIES",
        ),
        Ref("AggregationPolicyActionGrammar"),
        Ref("JoinPolicyActionGrammar"),
        Sequence(
            "ADD",
            "STORAGE",
            "LIFECYCLE",
            "POLICY",
            Ref("ObjectReferenceSegment"),
            "ON",
            Bracketed(
                Delimited(
                    Ref("ColumnReferenceSegment"),
                ),
            ),
        ),
        Sequence(
            "DROP",
            "STORAGE",
            "LIFECYCLE",
            "POLICY",
        ),
    )


class DataMetricFunctionActionSegment(BaseSegment):
    """Add, drop or modify data metric functions on a table or view.

    https://docs.snowflake.com/en/sql-reference/sql/alter-table
    https://docs.snowflake.com/en/sql-reference/sql/alter-view
    """

    type = "data_metric_function_action"

    # ON ( <col_name> [ , ... ] [ , TABLE <table_name>( <col_name> [ , ... ] ) ] )
    _on_columns = Sequence(
        "ON",
        Bracketed(
            Delimited(
                Sequence(
                    "TABLE",
                    OneOf(
                        Sequence(
                            Ref("TableReferenceSegment"),
                            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                        ),
                        Bracketed(
                            Ref("TableReferenceSegment"),
                            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                        ),
                    ),
                ),
                Ref("ColumnReferenceSegment"),
                optional=True,
            ),
        ),
    )

    _expectations = Delimited(
        Sequence(
            Ref("SingleIdentifierGrammar"),
            Bracketed(Ref("ExpressionSegment")),
        ),
    )

    _properties = AnySetOf(
        Sequence(
            "ANOMALY_DETECTION",
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
        ),
        Sequence(
            "SENSITIVITY",
            Ref("EqualsSegment"),
            OneOf(Ref("QuotedLiteralSegment"), Ref("NakedIdentifierSegment")),
        ),
        Sequence(
            "DATA_QUALITY_NOTIFICATION",
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
        ),
    )

    _add_options = AnySetOf(
        Sequence(
            "WITHIN",
            "GROUP",
            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
            Sequence("GROUP", "LIMIT", Ref("NumericLiteralSegment"), optional=True),
        ),
        Sequence("FILTER", Bracketed(Ref("ExpressionSegment"))),
        Sequence("EXPECTATION", _expectations),
        Sequence("EXECUTE", "AS", "ROLE", Ref("RoleReferenceSegment")),
        Sequence(
            "ANOMALY_DETECTION",
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
        ),
        Sequence(
            "SENSITIVITY",
            Ref("EqualsSegment"),
            OneOf(Ref("QuotedLiteralSegment"), Ref("NakedIdentifierSegment")),
        ),
    )

    _modify_action = OneOf(
        "SUSPEND",
        "RESUME",
        Sequence(OneOf("ADD", "MODIFY"), "EXPECTATION", _expectations),
        Sequence(
            "DROP",
            "EXPECTATION",
            Delimited(Ref("SingleIdentifierGrammar")),
        ),
        Sequence("FILTER", Bracketed(Ref("ExpressionSegment", optional=True))),
        Sequence("SET", _properties),
    )

    match_grammar = OneOf(
        # ADD DATA METRIC FUNCTION <name> ON (...) [ options ] [ , <name> ON (...) ... ]
        Sequence(
            "ADD",
            "DATA",
            "METRIC",
            "FUNCTION",
            Delimited(
                Sequence(
                    Ref("FunctionNameSegment"),
                    _on_columns,
                    Sequence(_add_options, optional=True),
                ),
            ),
        ),
        # DROP DATA METRIC FUNCTION <name> ON (...) [ , <name> ON (...) ... ]
        Sequence(
            "DROP",
            "DATA",
            "METRIC",
            "FUNCTION",
            Delimited(Sequence(Ref("FunctionNameSegment"), _on_columns)),
        ),
        # MODIFY DATA METRIC FUNCTION <name> [ ON (...) ] <action> [ , ... ]
        Sequence(
            "MODIFY",
            "DATA",
            "METRIC",
            "FUNCTION",
            Delimited(
                Sequence(
                    Ref("FunctionNameSegment"),
                    Sequence(_on_columns, optional=True),
                    _modify_action,
                ),
            ),
        ),
    )


class AlterTableTableColumnActionSegment(BaseSegment):
    """ALTER TABLE `tableColumnAction` per defined in Snowflake's grammar.

    https://docs.snowflake.com/en/sql-reference/sql/alter-table.html
    https://docs.snowflake.com/en/sql-reference/sql/alter-table-column.html

    If possible, please match the order of this sequence with what's defined in
    Snowflake's tableColumnAction grammar.
    """

    type = "alter_table_table_column_action"

    match_grammar = OneOf(
        # Add Column
        Sequence(
            "ADD",
            Ref.keyword("COLUMN", optional=True),
            # @TODO: Cannot specify IF NOT EXISTS if also specifying
            # DEFAULT, AUTOINCREMENT, IDENTITY UNIQUE, PRIMARY KEY, FOREIGN KEY, AS
            Ref("IfNotExistsGrammar", optional=True),
            # Handle Multiple Columns
            Delimited(
                Sequence(
                    Ref("IfNotExistsGrammar", optional=True),
                    Ref("ColumnReferenceSegment"),
                    Ref("DatatypeSegment"),
                    Sequence("NOT", "NULL", optional=True),
                    OneOf(
                        # Default & AS (virtual columns)
                        Sequence(
                            OneOf("DEFAULT", "AS"),
                            Ref("ExpressionSegment"),
                        ),
                        # Auto-increment/identity column
                        Sequence(
                            OneOf(
                                "AUTOINCREMENT",
                                "IDENTITY",
                            ),
                            OneOf(
                                # ( <start_num>, <step_num> )
                                Bracketed(
                                    Ref("NumericLiteralSegment"),
                                    Ref("CommaSegment"),
                                    Ref("NumericLiteralSegment"),
                                ),
                                # START <num> INCREMENT <num>
                                Sequence(
                                    "START",
                                    Ref("NumericLiteralSegment"),
                                    "INCREMENT",
                                    Ref("NumericLiteralSegment"),
                                ),
                                optional=True,
                            ),
                        ),
                        optional=True,
                    ),
                    # @TODO: Add support for `inlineConstraint`
                    Sequence(
                        Ref.keyword("WITH", optional=True),
                        "MASKING",
                        "POLICY",
                        Ref("FunctionNameSegment"),
                        Sequence(
                            "USING",
                            Bracketed(
                                Delimited(
                                    OneOf(
                                        Ref("ColumnReferenceSegment"),
                                        Ref("ExpressionSegment"),
                                    )
                                ),
                            ),
                            optional=True,
                        ),
                        optional=True,
                    ),
                    Ref("ProjectionPolicyGrammar", optional=True),
                    Ref("CommentClauseSegment", optional=True),
                ),
            ),
        ),
        # Rename column
        Sequence(
            "RENAME",
            "COLUMN",
            Ref("ColumnReferenceSegment"),
            "TO",
            Ref("ColumnReferenceSegment"),
        ),
        # Alter/Modify column(s)
        Sequence(
            OneOf("ALTER", "MODIFY"),
            OptionallyBracketed(
                Delimited(
                    OneOf(
                        # Add things
                        Sequence(
                            Ref.keyword("COLUMN", optional=True),
                            Ref("ColumnReferenceSegment"),
                            OneOf(
                                Sequence("DROP", "DEFAULT"),
                                Sequence(
                                    "SET",
                                    "DEFAULT",
                                    Ref("NakedIdentifierSegment"),
                                    Ref("DotSegment"),
                                    "NEXTVAL",
                                ),
                                Sequence(
                                    OneOf("SET", "DROP", optional=True),
                                    "NOT",
                                    "NULL",
                                ),
                                Sequence(
                                    Sequence(
                                        Sequence("SET", "DATA", optional=True),
                                        "TYPE",
                                        optional=True,
                                    ),
                                    Ref("DatatypeSegment"),
                                ),
                                Ref("CommentClauseSegment"),
                                Sequence("UNSET", "COMMENT"),
                            ),
                        ),
                        Sequence(
                            "COLUMN",
                            Ref("ColumnReferenceSegment"),
                            "SET",
                            "MASKING",
                            "POLICY",
                            Ref("FunctionNameSegment"),
                            Sequence(
                                "USING",
                                Bracketed(
                                    Delimited(
                                        OneOf(
                                            Ref("ColumnReferenceSegment"),
                                            Ref("ExpressionSegment"),
                                        )
                                    ),
                                ),
                                optional=True,
                            ),
                            Ref.keyword("FORCE", optional=True),
                        ),
                        Sequence(
                            "COLUMN",
                            Ref("ColumnReferenceSegment"),
                            "UNSET",
                            "MASKING",
                            "POLICY",
                        ),
                        Sequence(
                            "COLUMN",
                            Ref("ColumnReferenceSegment"),
                            "SET",
                            "PROJECTION",
                            "POLICY",
                            Ref("ObjectReferenceSegment"),
                            Ref.keyword("FORCE", optional=True),
                        ),
                        Sequence(
                            "COLUMN",
                            Ref("ColumnReferenceSegment"),
                            "UNSET",
                            "PROJECTION",
                            "POLICY",
                        ),
                        Sequence(
                            "COLUMN",
                            Ref("ColumnReferenceSegment"),
                            "SET",
                            "TAG",
                            Ref("TagReferenceSegment"),
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "COLUMN",
                            Ref("ColumnReferenceSegment"),
                            "UNSET",
                            "TAG",
                            Ref("TagReferenceSegment"),
                        ),
                    ),
                ),
            ),
        ),
        # Drop column
        Sequence(
            "DROP",
            Ref.keyword("COLUMN", optional=True),
            Delimited(
                Sequence(
                    Ref("IfExistsGrammar", optional=True),
                    Ref("ColumnReferenceSegment"),
                )
            ),
        ),
        # @TODO: Drop columns
        # vvvvv COPIED FROM ANSI vvvvv
        # @TODO: Removed these once `tableColumnAction` is properly supported.
        Sequence(
            OneOf("ADD", "MODIFY"),
            Ref.keyword("COLUMN", optional=True),
            Ref("ColumnDefinitionSegment"),
            OneOf(
                Sequence(OneOf("FIRST", "AFTER"), Ref("ColumnReferenceSegment")),
                # Bracketed Version of the same
                Ref("BracketedColumnReferenceListGrammar"),
                optional=True,
            ),
        ),
        Sequence(
            "DROP",
            "CONSTRAINT",
            Ref("ObjectReferenceSegment"),
        ),
    )


class AlterTableClusteringActionSegment(BaseSegment):
    """ALTER TABLE `clusteringAction` per defined in Snowflake's grammar.

    https://docs.snowflake.com/en/sql-reference/sql/alter-table.html#clustering-actions-clusteringaction
    """

    type = "alter_table_clustering_action"

    match_grammar = OneOf(
        Sequence(
            "CLUSTER",
            "BY",
            OneOf(
                Ref("FunctionSegment"),
                Bracketed(Delimited(Ref("ExpressionSegment"))),
            ),
        ),
        # N.B. RECLUSTER is deprecated:
        # https://docs.snowflake.com/en/user-guide/tables-clustering-manual.html
        Sequence(
            "RECLUSTER",
            Sequence(
                "MAX_SIZE",
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
                optional=True,
            ),
            Ref("WhereClauseSegment", optional=True),
        ),
        Sequence(
            OneOf(
                "SUSPEND",
                "RESUME",
            ),
            "RECLUSTER",
        ),
        Sequence(
            "DROP",
            "CLUSTERING",
            "KEY",
        ),
    )


class AlterTableConstraintActionSegment(BaseSegment):
    """ALTER TABLE `constraintAction` per defined in Snowflake's grammar.

    https://docs.snowflake.com/en/sql-reference/sql/alter-table.html#constraint-actions-constraintaction
    """

    type = "alter_table_constraint_action"

    match_grammar = OneOf(
        # Add Column
        Sequence(
            "ADD",
            Ref("OutOfLineConstraintPropertiesSegment"),
        ),
        # DROP { CONSTRAINT <name> | PRIMARY KEY | UNIQUE | FOREIGN KEY }
        #      ( <col_name> [ , ... ] ) [ CASCADE | RESTRICT ]
        Sequence(
            "DROP",
            OneOf(
                Sequence("CONSTRAINT", Ref("SingleIdentifierGrammar")),
                Sequence(
                    OneOf(
                        Ref("PrimaryKeyGrammar"),
                        Ref("ForeignKeyGrammar"),
                        Ref("UniqueKeyGrammar"),
                    ),
                    Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                ),
            ),
            OneOf("CASCADE", "RESTRICT", optional=True),
        ),
        # { ALTER | MODIFY } { CONSTRAINT <name> | PRIMARY KEY | UNIQUE
        #                    | FOREIGN KEY } ( <col_name> [ , ... ] )
        #     [ [ NOT ] ENFORCED ] [ VALIDATE | NOVALIDATE ] [ RELY | NORELY ]
        Sequence(
            OneOf("ALTER", "MODIFY"),
            OneOf(
                Sequence("CONSTRAINT", Ref("SingleIdentifierGrammar")),
                Ref("PrimaryKeyGrammar"),
                Ref("ForeignKeyGrammar"),
                Ref("UniqueKeyGrammar"),
            ),
            Bracketed(
                Delimited(Ref("ColumnReferenceSegment")),
                optional=True,
            ),
            AnySetOf(
                Sequence(Ref.keyword("NOT", optional=True), "ENFORCED"),
                OneOf("VALIDATE", "NOVALIDATE"),
                OneOf("RELY", "NORELY"),
            ),
        ),
        Sequence(
            "RENAME",
            "CONSTRAINT",
            Ref("SingleIdentifierGrammar"),
            "TO",
            Ref("SingleIdentifierGrammar"),
        ),
    )


class SearchOptimizationActionSegment(BaseSegment):
    """A search optimization action segment."""

    type = "search_optimization_action"
    match_grammar = Sequence(
        OneOf(
            Sequence(
                "ADD",
                "SEARCH",
                "OPTIMIZATION",
                Sequence(
                    "ON",
                    Delimited(Ref("SearchMethodWithTargetGrammar")),
                    Ref.keyword("EQUALITY", optional=True),
                    optional=True,
                ),
            ),
            Sequence(
                OneOf("DROP", "SUSPEND", "RESUME"),
                "SEARCH",
                "OPTIMIZATION",
                Sequence(
                    "ON",
                    Delimited(
                        Sequence(
                            OneOf(
                                Ref("SearchMethodWithTargetGrammar"),
                                Ref("NumericLiteralSegment"),
                                Ref("ColumnReferenceSegment"),
                            ),
                            Ref.keyword("EQUALITY", optional=True),
                        )
                    ),
                    optional=True,
                ),
            ),
        ),
    )


class TableColumnCommentActionSegment(BaseSegment):
    """A table column comment action segment."""

    type = "table_column_comment_action"
    match_grammar = Sequence(
        OneOf("ALTER", "MODIFY"),
        OptionallyBracketed(
            Delimited(
                Sequence(
                    Ref.keyword("COLUMN", optional=True),
                    Ref("ColumnReferenceSegment"),
                    OneOf(
                        Ref("CommentClauseSegment"),
                        Sequence(
                            "UNSET",
                            "COMMENT",
                        ),
                    ),
                )
            )
        ),
    )


class AlterDynamicTableColumnActionSegment(BaseSegment):
    """The column level `dataGovnPolicyTagAction` of `ALTER DYNAMIC TABLE`.

    https://docs.snowflake.com/en/sql-reference/sql/alter-dynamic-table
    """

    type = "alter_dynamic_table_column_action"

    match_grammar = Sequence(
        OneOf("ALTER", "MODIFY"),
        Ref.keyword("COLUMN", optional=True),
        Ref("ColumnReferenceSegment"),
        OneOf(
            Ref("MaskingPolicyActionGrammar"),
            Ref("ProjectionPolicyActionGrammar"),
            Sequence("SET", Ref("TagEqualsSegment")),
            Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
        ),
    )


class AlterDynamicTableStatementSegment(BaseSegment):
    """An `ALTER DYNAMIC TABLE` Statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-dynamic-table
    """

    type = "alter_dynamic_table_statement"
    match_grammar = Sequence(
        "ALTER",
        "DYNAMIC",
        "TABLE",
        Ref("IfExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        OneOf(
            "SUSPEND",
            "RESUME",
            Sequence("RENAME", "TO", Ref("TableReferenceSegment")),
            Sequence("SWAP", "WITH", Ref("TableReferenceSegment")),
            # Only a REFRESH may target several dynamic tables at once.
            Sequence(
                AnyNumberOf(
                    Sequence(Ref("CommaSegment"), Ref("TableReferenceSegment")),
                    min_times=1,
                ),
                "REFRESH",
                Sequence("COPY", "SESSION", optional=True),
            ),
            Sequence("REFRESH", Sequence("COPY", "SESSION", optional=True)),
            Ref("AlterTableClusteringActionSegment"),
            Ref("TableColumnCommentActionSegment"),
            Ref("AlterDynamicTableColumnActionSegment"),
            Ref("DataGovernancePolicyTagActionSegment"),
            Ref("SearchOptimizationActionSegment"),
            Sequence(
                "SET",
                Delimited(
                    Ref("CommentEqualsClauseSegment"),
                    Sequence(
                        "TARGET_LAG",
                        Ref("EqualsSegment"),
                        OneOf(Ref("QuotedLiteralSegment"), "DOWNSTREAM"),
                    ),
                    Sequence(
                        "WAREHOUSE",
                        Ref("EqualsSegment"),
                        OneOf(
                            Ref("ObjectReferenceSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                    ),
                    Sequence(
                        "DATA_RETENTION_TIME_IN_DAYS",
                        Ref("EqualsSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                    Sequence(
                        "MAX_DATA_EXTENSION_TIME_IN_DAYS",
                        Ref("EqualsSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                    Sequence(
                        "DEFAULT_DDL_COLLATION",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Ref("LogLevelEqualsSegment"),
                    Sequence(
                        "CONTACT",
                        Bracketed(
                            Delimited(
                                Sequence(
                                    Ref("PurposeGrammar"),
                                    Ref("EqualsSegment"),
                                    Ref("ObjectReferenceSegment"),
                                )
                            )
                        ),
                    ),
                    Sequence(
                        "IMMUTABLE",
                        "WHERE",
                        Bracketed(Ref("ExpressionSegment")),
                    ),
                    Ref("FrozenWhereGrammar"),
                    Sequence(
                        "SCHEDULER",
                        Ref("EqualsSegment"),
                        OneOf("DISABLE", "ENABLE"),
                    ),
                    Sequence(
                        "INITIALIZATION_WAREHOUSE",
                        Ref("EqualsSegment"),
                        OneOf(
                            Ref("ObjectReferenceSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                    ),
                    Ref("ExecuteAsUserGrammar"),
                    Sequence(
                        "ROW_TIMESTAMP",
                        Ref("EqualsSegment"),
                        Ref("BooleanLiteralGrammar"),
                    ),
                ),
            ),
            Sequence(
                "UNSET",
                Delimited(
                    "COMMENT",
                    "DATA_RETENTION_TIME_IN_DAYS",
                    "MAX_DATA_EXTENSION_TIME_IN_DAYS",
                    "DEFAULT_DDL_COLLATION",
                    "LOG_LEVEL",
                    Sequence("CONTACT", Ref("PurposeGrammar")),
                    "IMMUTABLE",
                    "INITIALIZATION_WAREHOUSE",
                    "ROW_TIMESTAMP",
                    Sequence("FROZEN", "WHERE"),
                    Sequence("EXECUTE", "AS", "USER"),
                    Sequence("DCM", "PROJECT"),
                ),
            ),
        ),
    )


class CreateGitRepositoryStatementSegment(BaseSegment):
    """A Snowflake `CREATE GIT REPOSITORY` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-git-repository
    """

    type = "create_git_repository_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "GIT",
        "REPOSITORY",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        AnySetOf(
            Sequence("ORIGIN", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
            Sequence(
                "API_INTEGRATION",
                Ref("EqualsSegment"),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "GIT_CREDENTIALS",
                Ref("EqualsSegment"),
                Ref("ObjectReferenceSegment"),
            ),
            Ref("CommentEqualsClauseSegment"),
            Ref("TagBracketedEqualsSegment"),
        ),
    )


class CreateImageRepositoryStatementSegment(BaseSegment):
    """A Snowflake `CREATE IMAGE REPOSITORY` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-image-repository
    """

    type = "create_image_repository_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "IMAGE",
        "REPOSITORY",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        AnySetOf(
            Sequence(
                "ENCRYPTION",
                Ref("EqualsSegment"),
                Bracketed(
                    Sequence("TYPE", Ref("EqualsSegment"), Ref("QuotedLiteralSegment"))
                ),
            ),
            Ref("CommentEqualsClauseSegment"),
            Ref("TagBracketedEqualsSegment"),
        ),
    )


class AlterImageRepositoryStatementSegment(BaseSegment):
    """A Snowflake `ALTER IMAGE REPOSITORY` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-image-repository
    """

    type = "alter_image_repository_statement"

    match_grammar = Sequence(
        "ALTER",
        "IMAGE",
        "REPOSITORY",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence(
                "SET",
                OneOf(Ref("CommentEqualsClauseSegment"), Ref("TagEqualsSegment")),
            ),
            Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
            Sequence("UNSET", "COMMENT"),
        ),
    )


class AlterGitRepositoryStatementSegment(BaseSegment):
    """A Snowflake `ALTER GIT REPOSITORY` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-git-repository
    """

    type = "alter_git_repository_statement"

    match_grammar = Sequence(
        "ALTER",
        "GIT",
        "REPOSITORY",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            "FETCH",
            Sequence("SET", Ref("TagEqualsSegment")),
            Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
            Sequence(
                "SET",
                AnySetOf(
                    Sequence(
                        "GIT_CREDENTIALS",
                        Ref("EqualsSegment"),
                        Ref("ObjectReferenceSegment"),
                    ),
                    Sequence(
                        "API_INTEGRATION",
                        Ref("EqualsSegment"),
                        Ref("ObjectReferenceSegment"),
                    ),
                    Ref("CommentEqualsClauseSegment"),
                ),
            ),
            Sequence(
                "UNSET",
                Delimited(OneOf("GIT_CREDENTIALS", "COMMENT")),
            ),
        ),
    )


class AlterWarehouseStatementSegment(BaseSegment):
    """An `ALTER WAREHOUSE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-warehouse.html

    """

    type = "alter_warehouse_statement"

    # These actions accept the warehouse name being omitted, in which case
    # they apply to the warehouse in use for the session.
    _session_actions = OneOf(
        "SUSPEND",
        Sequence(
            "RESUME",
            Sequence("IF", "SUSPENDED", optional=True),
        ),
        Sequence("ABORT", "ALL", "QUERIES"),
    )

    match_grammar = Sequence(
        "ALTER",
        "WAREHOUSE",
        Ref("IfExistsGrammar", optional=True),
        OneOf(
            _session_actions,
            Sequence(
                Ref("ObjectReferenceSegment"),
                OneOf(
                    _session_actions,
                    # Adaptive warehouses only:
                    "ENABLE",
                    "DISABLE",
                    # Interactive warehouses only:
                    Sequence(
                        OneOf("ADD", "DROP"),
                        "TABLES",
                        Bracketed(Delimited(Ref("TableReferenceSegment"))),
                    ),
                ),
            ),
            Sequence(
                Ref("ObjectReferenceSegment"),
                "RENAME",
                "TO",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                Ref("ObjectReferenceSegment", optional=True),
                "SET",
                OneOf(
                    AnyNumberOf(
                        Ref("CommaSegment", optional=True),
                        Ref("WarehouseObjectPropertiesSegment"),
                        Ref("CommentEqualsClauseSegment"),
                        Ref("WarehouseObjectParamsSegment"),
                    ),
                    Ref("TagEqualsSegment"),
                ),
            ),
            Sequence(
                Ref("ObjectReferenceSegment"),
                "UNSET",
                OneOf(
                    Sequence("DCM", "PROJECT"),
                    Delimited(Ref("NakedIdentifierSegment")),
                    Sequence("TAG", Delimited(Ref("TagReferenceSegment"))),
                ),
            ),
        ),
    )


class AlterShareStatementSegment(BaseSegment):
    """An `ALTER SHARE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-share.html

    """

    type = "alter_share_statement"
    match_grammar = Sequence(
        "ALTER",
        "SHARE",
        Ref("IfExistsGrammar", optional=True),
        Ref("NakedIdentifierSegment"),
        OneOf(
            Sequence(
                OneOf(
                    "ADD",
                    "REMOVE",
                ),
                "ACCOUNTS",
                Ref("EqualsSegment"),
                Delimited(Ref("ObjectReferenceSegment")),
                Sequence(
                    "SHARE_RESTRICTIONS",
                    Ref("EqualsSegment"),
                    Ref("BooleanLiteralGrammar"),
                    optional=True,
                ),
            ),
            Sequence(
                "SET",
                OneOf(
                    Sequence(
                        "ACCOUNTS",
                        Ref("EqualsSegment"),
                        Delimited(Ref("ObjectReferenceSegment")),
                        Ref("CommentEqualsClauseSegment", optional=True),
                    ),
                    Ref("CommentEqualsClauseSegment"),
                    Ref("TagEqualsSegment"),
                ),
            ),
            Sequence(
                "UNSET",
                "TAG",
                Ref("TagReferenceSegment"),
                AnyNumberOf(
                    Ref("CommaSegment"), Ref("TagReferenceSegment"), optional=True
                ),
            ),
            Sequence("UNSET", "COMMENT"),
        ),
    )


class AlterStorageIntegrationSegment(BaseSegment):
    """An `ALTER STORAGE INTEGRATION` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-storage-integration
    """

    type = "alter_storage_integration_statement"

    match_grammar = Sequence(
        "ALTER",
        Ref.keyword("STORAGE", optional=True),
        "INTEGRATION",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence(
                "SET",
                OneOf(
                    Ref("TagEqualsSegment", optional=True),
                    AnySetOf(
                        Ref("CommentEqualsClauseSegment"),
                        Sequence(
                            "ENABLED",
                            Ref("EqualsSegment"),
                            Ref("BooleanLiteralGrammar"),
                        ),
                        Sequence(
                            "USE_PRIVATELINK_ENDPOINT",
                            Ref("EqualsSegment"),
                            Ref("BooleanLiteralGrammar"),
                        ),
                        OneOf(
                            AnySetOf(
                                Sequence(
                                    "STORAGE_AWS_ROLE_ARN",
                                    Ref("EqualsSegment"),
                                    Ref("QuotedLiteralSegment"),
                                ),
                                Sequence(
                                    "STORAGE_AWS_OBJECT_ACL",
                                    Ref("EqualsSegment"),
                                    Ref("QuotedLiteralSegment"),
                                ),
                            ),
                            AnySetOf(
                                Sequence(
                                    "AZURE_TENANT_ID",
                                    Ref("EqualsSegment"),
                                    Ref("QuotedLiteralSegment"),
                                ),
                            ),
                        ),
                        Sequence(
                            "STORAGE_ALLOWED_LOCATIONS",
                            Ref("EqualsSegment"),
                            OneOf(
                                Bracketed(
                                    Delimited(
                                        OneOf(
                                            Ref("S3Path"),
                                            Ref("GCSPath"),
                                            Ref("AzureBlobStoragePath"),
                                        )
                                    )
                                ),
                                Bracketed(
                                    Ref("QuotedStarSegment"),
                                ),
                            ),
                        ),
                        Sequence(
                            "STORAGE_BLOCKED_LOCATIONS",
                            Ref("EqualsSegment"),
                            Bracketed(
                                Delimited(
                                    OneOf(
                                        Ref("S3Path"),
                                        Ref("GCSPath"),
                                        Ref("AzureBlobStoragePath"),
                                    )
                                )
                            ),
                        ),
                    ),
                ),
            ),
            Sequence(
                "UNSET",
                OneOf(
                    Sequence(
                        "TAG", Delimited(Ref("TagReferenceSegment")), optional=True
                    ),
                    "COMMENT",
                    "ENABLED",
                    "STORAGE_BLOCKED_LOCATIONS",
                ),
            ),
        ),
    )


class AlterExternalTableStatementSegment(BaseSegment):
    """An `ALTER EXTERNAL TABLE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-external-table.html
    """

    type = "alter_external_table_statement"

    match_grammar = Sequence(
        "ALTER",
        "EXTERNAL",
        "TABLE",
        Ref("IfExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence("REFRESH", Ref("QuotedLiteralSegment", optional=True)),
            Sequence(
                OneOf("ADD", "REMOVE"),
                "FILES",
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
            Sequence(
                "SET",
                Sequence(
                    "AUTO_REFRESH",
                    Ref("EqualsSegment"),
                    Ref("BooleanLiteralGrammar"),
                    optional=True,
                ),
                Ref("TagEqualsSegment", optional=True),
            ),
            Sequence("UNSET", Ref("TagEqualsSegment")),
            Sequence("DROP", "PARTITION", "LOCATION", Ref("QuotedLiteralSegment")),
            Sequence(
                "ADD",
                "PARTITION",
                Bracketed(
                    Delimited(
                        Sequence(
                            Ref("ColumnReferenceSegment"),
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                    ),
                ),
                "LOCATION",
                Ref("QuotedLiteralSegment"),
            ),
        ),
    )


class CommentEqualsClauseSegment(BaseSegment):
    """A comment clause.

    e.g. COMMENT = 'view/table description'
    """

    type = "comment_equals_clause"
    match_grammar = Sequence(
        "COMMENT",
        Ref("EqualsSegment"),
        OneOf(Ref("QuotedLiteralSegment"), Ref("DoubleQuotedLiteralSegment")),
    )


class TagBracketedEqualsSegment(BaseSegment):
    """A tag clause.

    e.g. TAG (tag1 = 'value1', tag2 = 'value2')
    """

    type = "tag_bracketed_equals"
    match_grammar = Sequence(
        Sequence("WITH", optional=True),
        "TAG",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("TagReferenceSegment"),
                    Ref("EqualsSegment"),
                    OneOf(
                        Ref("QuotedLiteralSegment"), Ref("DoubleQuotedLiteralSegment")
                    ),
                )
            ),
        ),
    )


class LogLevelEqualsSegment(BaseSegment):
    """LOG_LEVEL clause.

    https://docs.snowflake.com/en/sql-reference/parameters#label-log-level
    """

    type = "log_level_equals"
    match_grammar = Sequence(
        "LOG_LEVEL",
        Ref("EqualsSegment"),
        OneOf(
            "TRACE",
            "DEBUG",
            "INFO",
            "WARN",
            "ERROR",
            "FATAL",
            "OFF",
            # The documented form quotes the level; only the documented
            # values are accepted.
            MultiStringParser(
                [
                    "'TRACE'",
                    "'DEBUG'",
                    "'INFO'",
                    "'WARN'",
                    "'ERROR'",
                    "'FATAL'",
                    "'OFF'",
                ],
                CodeSegment,
                type="quoted_literal",
            ),
        ),
    )


class TraceLevelEqualsSegment(BaseSegment):
    """TRACE_LEVEL clause.

    https://docs.snowflake.com/en/sql-reference/parameters#trace-level
    """

    type = "trace_level_equals"
    match_grammar = Sequence(
        "TRACE_LEVEL",
        Ref("EqualsSegment"),
        OneOf(
            "ALWAYS",
            "ON_EVENT",
            "OFF",
            # The documented form quotes the level; only the documented
            # values are accepted.
            MultiStringParser(
                ["'ALWAYS'", "'ON_EVENT'", "'OFF'"],
                CodeSegment,
                type="quoted_literal",
            ),
        ),
    )


class MetricLevelEqualsSegment(BaseSegment):
    """METRIC_LEVEL clause.

    https://docs.snowflake.com/en/sql-reference/parameters#metric-level
    """

    type = "metric_level_equals"
    match_grammar = Sequence(
        "METRIC_LEVEL",
        Ref("EqualsSegment"),
        OneOf(
            "ALL",
            "NONE",
            # The documented form quotes the level; only the documented
            # values are accepted.
            MultiStringParser(
                ["'ALL'", "'NONE'"],
                CodeSegment,
                type="quoted_literal",
            ),
        ),
    )


class AutoEventLoggingEqualsSegment(BaseSegment):
    """AUTO_EVENT_LOGGING clause.

    https://docs.snowflake.com/en/sql-reference/parameters#auto-event-logging
    """

    type = "auto_event_logging_equals"
    match_grammar = Sequence(
        "AUTO_EVENT_LOGGING",
        Ref("EqualsSegment"),
        OneOf(
            "LOGGING",
            "TRACING",
            "ALL",
            "OFF",
            # The documented form quotes the level; only the documented
            # values are accepted.
            MultiStringParser(
                ["'LOGGING'", "'TRACING'", "'ALL'", "'OFF'"],
                CodeSegment,
                type="quoted_literal",
            ),
        ),
    )


class ExternalAccessIntegrationsEqualsSegment(BaseSegment):
    """EXTERNAL_ACCESS_INTEGRATIONS clause.

    https://docs.snowflake.com/en/sql-reference/sql/alter-function
    https://docs.snowflake.com/en/sql-reference/sql/create-external-access-integration
    """

    type = "external_access_integration_equals"
    match_grammar = Sequence(
        "EXTERNAL_ACCESS_INTEGRATIONS",
        Ref("EqualsSegment"),
        Bracketed(
            Delimited(
                Sequence(
                    AnyNumberOf(
                        Sequence(
                            Ref("SingleIdentifierGrammar"),
                            Ref("DotSegment"),
                            optional=True,
                        )
                    ),
                    Ref("SingleIdentifierGrammar"),
                )
            )
        ),
    )


class SecretsEqualsSegment(BaseSegment):
    """SECRETS clause.

    https://docs.snowflake.com/en/sql-reference/sql/alter-function
    https://docs.snowflake.com/en/sql-reference/sql/create-external-access-integration
    """

    type = "external_access_integration_equals"
    match_grammar = Sequence(
        "SECRETS",
        Ref("EqualsSegment"),
        Bracketed(
            Sequence(
                Delimited(
                    Sequence(
                        Ref("QuotedLiteralSegment"),
                        Ref("EqualsSegment"),
                        AnyNumberOf(
                            Sequence(
                                Ref("SingleIdentifierGrammar"),
                                Ref("DotSegment"),
                                optional=True,
                            ),
                        ),
                        Ref("SingleIdentifierGrammar"),
                    )
                )
            )
        ),
    )


class TagEqualsSegment(BaseSegment):
    """A tag clause.

    e.g. TAG tag1 = 'value1', tag2 = 'value2'
    """

    type = "tag_equals"
    match_grammar = Sequence(
        "TAG",
        Delimited(
            Sequence(
                Ref("TagReferenceSegment"),
                Ref("EqualsSegment"),
                OneOf(Ref("QuotedLiteralSegment"), Ref("DoubleQuotedLiteralSegment")),
            )
        ),
    )


class UnorderedSelectStatementSegment(ansi.UnorderedSelectStatementSegment):
    """A snowflake unordered `SELECT` statement including optional Qualify.

    https://docs.snowflake.com/en/sql-reference/constructs/qualify.html
    """

    type = "select_statement"

    match_grammar = ansi.UnorderedSelectStatementSegment.match_grammar.copy(
        insert=[Ref("QualifyClauseSegment", optional=True)],
        before=Ref("OverlapsClauseSegment", optional=True),
    ).copy(
        insert=[
            Ref("IntoClauseSegment", optional=True),
        ],
        before=Ref("FromClauseSegment", optional=True),
    )


class IntoClauseSegment(BaseSegment):
    """This is an `INTO` clause for assigning variables in a select statement."""

    type = "into_clause"

    match_grammar = Sequence(
        "INTO",
        Delimited(Ref("BindVariableSegment")),
    )


class ShareReferenceSegment(BaseSegment):
    """A share reference segment."""

    type = "share_reference"
    match_grammar = Ref("ObjectReferenceSegment")


class AccessSchemaObjectSegment(ansi.AccessSchemaObjectSegment):
    """An access schema object segment."""

    match_grammar: Matchable = OneOf(
        "TABLE",
        "VIEW",
        "STAGE",
        "FUNCTION",
        "PROCEDURE",
        "ROUTINE",
        "SEQUENCE",
        "SECRET",
        "STREAM",
        "STREAMLIT",
        "TASK",
        "PIPE",
        "NOTEBOOK",
        "MODEL",
        "WORKSPACE",
        Sequence("DBT", "PROJECT"),
        Sequence("DCM", "PROJECT"),
        Sequence("MCP", "SERVER"),
        Sequence("SEMANTIC", "VIEW"),
        Sequence("MATERIALIZED", "VIEW"),
        Sequence("DYNAMIC", "TABLE"),
        Sequence("EXTERNAL", "TABLE"),
        Sequence(OneOf("TEMP", "TEMPORARY"), "TABLE"),
        Sequence("FILE", "FORMAT"),
        Sequence("SESSION", "POLICY"),
        Sequence("MASKING", "POLICY"),
        Sequence("ROW", "ACCESS", "POLICY"),
        Sequence("AGGREGATION", "POLICY"),
        Sequence("PROJECTION", "POLICY"),
        Sequence("CORTEX", "SEARCH", "SERVICE"),
        Sequence("GIT", "REPOSITORY"),
        Sequence("IMAGE", "REPOSITORY"),
    )


class AccessSchemaPluralObjectSegment(ansi.AccessSchemaPluralObjectSegment):
    """An access schema plural object segment."""

    match_grammar: Matchable = OneOf(
        "TABLES",
        "VIEWS",
        "STAGES",
        "FUNCTIONS",
        "PROCEDURES",
        "ROUTINES",
        "SEQUENCES",
        "SECRETS",
        "STREAMS",
        "STREAMLITS",
        "TASKS",
        "PIPES",
        "NOTEBOOKS",
        "MODELS",
        "WORKSPACES",
        Sequence("DBT", "PROJECTS"),
        Sequence("MCP", "SERVERS"),
        Sequence("DCM", "PROJECTS"),
        Sequence("SEMANTIC", "VIEWS"),
        Sequence("GIT", "REPOSITORIES"),
    )


class AccessObjectSegment(ansi.AccessObjectSegment):
    """An access object segment."""

    match_grammar: Matchable = OneOf(
        "ACCOUNT",
        # Inherited grants support the account-wide container, which is not
        # followed by an object reference:
        # https://docs.snowflake.com/en/user-guide/inherited-grants-using
        Sequence(
            "ALL",
            OneOf(
                Ref("AccessSchemaPluralObjectSegment"),
                Sequence("MATERIALIZED", "VIEWS"),
                Sequence("EXTERNAL", "TABLES"),
                Sequence("DYNAMIC", "TABLES"),
                Sequence("ICEBERG", "TABLES"),
                Sequence("FILE", "FORMATS"),
                "SCHEMAS",
                "WAREHOUSES",
            ),
            "IN",
            "ACCOUNT",
        ),
        Sequence(
            OneOf(
                Sequence("RESOURCE", "MONITOR"),
                Sequence("COMPUTE", "POOL"),
                Sequence("EXTERNAL", "VOLUME"),
                "WAREHOUSE",
                "DATABASE",
                "DOMAIN",
                "INTEGRATION",
                "SCHEMA",
                "ROLE",
                "USER",
                Sequence("ALL", "SCHEMAS", "IN", "DATABASE"),
                Sequence("FUTURE", "SCHEMAS", "IN", "DATABASE"),
                Ref("AccessSchemaObjectSegment"),
                Sequence(
                    OneOf("ALL", "FUTURE"),
                    OneOf(
                        Ref("AccessSchemaPluralObjectSegment"),
                        Sequence("MATERIALIZED", "VIEWS"),
                        Sequence("EXTERNAL", "TABLES"),
                        Sequence("DYNAMIC", "TABLES"),
                        Sequence("ICEBERG", "TABLES"),
                        Sequence("FILE", "FORMATS"),
                    ),
                    "IN",
                    OneOf("DATABASE", "SCHEMA"),
                ),
                Sequence("DATABASE", "ROLE"),
                optional=True,
            ),
            Delimited(
                Ref("ObjectReferenceSegment"),
                Sequence(
                    Ref("FunctionNameSegment"),
                    Ref("FunctionSignatureParameterListSegment", optional=True),
                ),
                terminators=["TO", "FROM"],
            ),
        ),
    )


class AccessPermissionSegment(ansi.AccessPermissionSegment):
    """An access permission segment."""

    match_grammar: Matchable = OneOf(
        Sequence(
            "CREATE",
            OneOf(
                "ACCOUNT",
                "ROLE",
                "USER",
                "WAREHOUSE",
                "DATABASE",
                Sequence("DATABASE", "ROLE"),
                "INTEGRATION",
                "SHARE",
                "TAG",
                Sequence("DATA", "EXCHANGE", "LISTING"),
                Sequence("NETWORK", "POLICY"),
            ),
        ),
        Sequence(
            "DEFINE",
            OneOf(
                "ROLE",
                "WAREHOUSE",
                "DATABASE",
                "TAG",
            ),
        ),
        Sequence("APPLY", "MASKING", "POLICY"),
        Sequence("APPLY", "ROW", "ACCESS", "POLICY"),
        Sequence("APPLY", "AGGREGATION", "POLICY"),
        Sequence("APPLY", "PROJECTION", "POLICY"),
        Sequence("APPLY", "SESSION", "POLICY"),
        Sequence("APPLY", "TAG"),
        Sequence("ATTACH", "POLICY"),
        Sequence(
            "EXECUTE",
            OneOf("ALERT", Sequence(Ref.keyword("MANAGED", optional=True), "TASK")),
        ),
        Sequence("IMPORT", "SHARE"),
        Sequence(
            "MANAGE",
            OneOf(
                "GRANTS",
                Sequence(OneOf("ACCOUNT", "ORGANIZATION", "USER"), "SUPPORT", "CASES"),
            ),
        ),
        Sequence("MONITOR", OneOf("EXECUTION", "USAGE")),
        Sequence("OVERRIDE", "SHARE", "RESTRICTIONS"),
        Sequence("SERVICE", OneOf("READ", "WRITE")),
        Sequence(
            OneOf(
                Sequence(
                    "CREATE",
                    OneOf(
                        "SCHEMA",
                        Ref("AccessSchemaObjectSegment"),
                    ),
                ),
                Sequence("IMPORTED", "PRIVILEGES"),
                "APPLY",
                "CONNECT",
                "CREATE",
                "DELETE",
                "EXECUTE",
                "INSERT",
                "MODIFY",
                "MONITOR",
                "OPERATE",
                "OWNERSHIP",
                "READ",
                "REFERENCE_USAGE",
                "REFERENCES",
                "SELECT",
                "TEMP",
                "TEMPORARY",
                "TRIGGER",
                "TRUNCATE",
                "UPDATE",
                "USAGE",
                "USE_ANY_ROLE",
                "WRITE",
                Sequence("ALL", Ref.keyword("PRIVILEGES", optional=True)),
            ),
            Ref("BracketedColumnReferenceListGrammar", optional=True),
        ),
    )


class AccessTargetSegment(ansi.AccessTargetSegment):
    """An access target."""

    match_grammar = OneOf(
        Sequence("APPLICATION", Delimited(Ref("ObjectReferenceSegment"))),
        Sequence("USER", Delimited(Ref("UserReferenceSegment"))),
        Sequence("ROLE", Delimited(Ref("RoleReferenceSegment"))),
        Sequence("SHARE", Delimited(Ref("ShareReferenceSegment"))),
        Sequence("DATABASE", "ROLE", Delimited(Ref("DatabaseRoleReferenceSegment"))),
        Delimited(Ref("UserReferenceSegment")),
        Delimited(Ref("FunctionSegment")),
        "PUBLIC",
    )


class GrantStatementSegment(ansi.GrantStatementSegment):
    """A GRANT statement."""

    match_grammar = Sequence(
        "GRANT",
        OneOf(
            Sequence(
                # https://docs.snowflake.com/en/user-guide/inherited-grants-using
                Ref.keyword("INHERITED", optional=True),
                Ref("AccessPermissionsSegment"),
                "ON",
                Ref("AccessObjectSegment"),
            ),
            Sequence("ROLE", Ref("RoleReferenceSegment")),
            Sequence("DATABASE", "ROLE", Ref("DatabaseRoleReferenceSegment")),
            Sequence("OWNERSHIP", "ON", "USER", Ref("UserReferenceSegment")),
            Sequence(
                "ADD",
                "SEARCH",
                "OPTIMIZATION",
                "ON",
                "SCHEMA",
                Ref("SchemaReferenceSegment"),
            ),
            Sequence("APPLICATION", "ROLE", Ref("ApplicationRoleReferenceSegment")),
            # In the case where a role is granted non-explicitly,
            # e.g. GRANT ROLE_NAME TO OTHER_ROLE_NAME
            # See https://docs.snowflake.com/en/sql-reference/sql/grant-role.html
            Ref("UserReferenceSegment"),
        ),
        "TO",
        Ref("AccessTargetSegment"),
        OneOf(
            Sequence("WITH", "GRANT", "OPTION"),
            Sequence("WITH", "ADMIN", "OPTION"),
            Sequence(OneOf("REVOKE", "COPY"), "CURRENT", "GRANTS"),
            optional=True,
        ),
        Sequence(
            "GRANTED",
            "BY",
            OneOf(
                "CURRENT_USER",
                "SESSION_USER",
                Ref("UserReferenceSegment"),
            ),
            optional=True,
        ),
    )


class RevokeStatementSegment(ansi.RevokeStatementSegment):
    """A `REVOKE` statement."""

    match_grammar = Sequence(
        "REVOKE",
        Sequence("GRANT", "OPTION", "FOR", optional=True),
        OneOf(
            Sequence(
                # https://docs.snowflake.com/en/user-guide/inherited-grants-using
                Ref.keyword("INHERITED", optional=True),
                Ref("AccessPermissionsSegment"),
                "ON",
                Ref("AccessObjectSegment"),
            ),
            Sequence("ROLE", Ref("RoleReferenceSegment")),
            Sequence("DATABASE", "ROLE", Ref("DatabaseRoleReferenceSegment")),
            Sequence("OWNERSHIP", "ON", "USER", Ref("UserReferenceSegment")),
        ),
        "FROM",
        Ref("AccessTargetSegment"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateCloneStatementSegment(BaseSegment):
    """A snowflake `CREATE ... CLONE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-clone.html
    """

    type = "create_clone_statement"
    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        OneOf(
            "DATABASE",
            "SCHEMA",
            Sequence(Sequence("DYNAMIC", optional=True), "TABLE"),
            "SEQUENCE",
            Sequence("FILE", "FORMAT"),
            "STAGE",
            "STREAM",
            "TASK",
        ),
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        "CLONE",
        Ref("ObjectReferenceSegment"),
        OneOf(
            Ref("FromAtExpressionSegment"),
            Ref("FromBeforeExpressionSegment"),
            optional=True,
        ),
        Sequence("COPY", "GRANTS", optional=True),
    )


class CreateDatabaseStatementSegment(ansi.CreateDatabaseStatementSegment):
    """A `CREATE DATABASE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-database.html
    """

    type = "create_database_statement"
    match_grammar = Sequence(
        "CREATE",
        Ref("AlterOrReplaceGrammar", optional=True),
        Sequence("TRANSIENT", optional=True),
        "DATABASE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("DatabaseReferenceSegment"),
        OneOf(
            Sequence("FROM", "SHARE", Ref("ObjectReferenceSegment")),
            Sequence("FROM", "LISTING", Ref("QuotedLiteralSegment")),
            Sequence(
                "FROM",
                "BACKUP",
                "SET",
                Ref("ObjectReferenceSegment"),
                "IDENTIFIER",
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "AS",
                "REPLICA",
                "OF",
                Ref("ObjectReferenceSegment"),
                Sequence(
                    "DATA_RETENTION_TIME_IN_DAYS",
                    Ref("EqualsSegment"),
                    Ref("NumericLiteralSegment"),
                    optional=True,
                ),
            ),
            Sequence(
                Sequence(
                    "CLONE",
                    Ref("ObjectReferenceSegment"),
                    OneOf(
                        Ref("FromAtExpressionSegment"),
                        Ref("FromBeforeExpressionSegment"),
                        optional=True,
                    ),
                    Sequence(
                        "IGNORE",
                        "TABLES",
                        "WITH",
                        "INSUFFICIENT",
                        "DATA",
                        "RETENTION",
                        optional=True,
                    ),
                    Sequence("IGNORE", "HYBRID", "TABLES", optional=True),
                    optional=True,
                ),
                AnySetOf(
                    Sequence(
                        "DATA_RETENTION_TIME_IN_DAYS",
                        Ref("EqualsSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                    Sequence(
                        "MAX_DATA_EXTENSION_TIME_IN_DAYS",
                        Ref("EqualsSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                    Sequence(
                        "EXTERNAL_VOLUME",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "CATALOG",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "REPLACE_INVALID_CHARACTERS",
                        Ref("EqualsSegment"),
                        Ref("BooleanLiteralGrammar"),
                    ),
                    Sequence(
                        "DEFAULT_DDL_COLLATION",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "STORAGE_SERIALIZATION_POLICY",
                        Ref("EqualsSegment"),
                        OneOf("COMPATIBLE", "OPTIMIZED"),
                    ),
                    Ref("CommentEqualsClauseSegment"),
                    Sequence(
                        "CATALOG_SYNC",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "CATALOG_SYNC_NAMESPACE_MODE",
                        Ref("EqualsSegment"),
                        OneOf("NEST", "FLATTEN"),
                    ),
                    Sequence(
                        "CATALOG_SYNC_NAMESPACE_FLATTEN_DELIMITER",
                        Ref("EqualsSegment"),
                        Ref("CatalogSyncNamespaceFlattenDelimeter"),
                    ),
                    Ref("LogLevelEqualsSegment"),
                    Ref("MetricLevelEqualsSegment"),
                    Ref("TraceLevelEqualsSegment"),
                    Sequence(
                        "OBJECT_VISIBILITY",
                        Ref("EqualsSegment"),
                        OneOf("PRIVILEGED", Ref("DollarQuotedUDFBody")),
                    ),
                    Sequence(
                        "ENABLE_DATA_COMPACTION",
                        Ref("EqualsSegment"),
                        Ref("BooleanLiteralGrammar"),
                    ),
                    optional=True,
                ),
                Ref("TagBracketedEqualsSegment", optional=True),
                Sequence(
                    "WITH",
                    "CONTACT",
                    Bracketed(
                        Delimited(
                            Sequence(
                                Ref("PurposeGrammar"),
                                Ref("EqualsSegment"),
                                Ref("ObjectReferenceSegment"),
                            )
                        )
                    ),
                    optional=True,
                ),
            ),
            optional=True,
        ),
    )


class CreateProcedureStatementSegment(BaseSegment):
    """A snowflake `CREATE ... PROCEDURE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-procedure.html
    """

    type = "create_procedure_statement"
    match_grammar = Sequence(
        OneOf(
            Sequence(
                "CREATE",
                Ref("AlterOrReplaceGrammar", optional=True),
                Sequence("SECURE", optional=True),
                Ref("TemporaryGrammar", optional=True),
                "PROCEDURE",
                Ref("IfNotExistsGrammar", optional=True),
            ),
            Sequence("DEFINE", Sequence("SECURE", optional=True), "PROCEDURE"),
        ),
        Ref("FunctionNameSegment"),
        Ref("ProcedureParameterListSegment"),
        Sequence("COPY", "GRANTS", optional=True),
        "RETURNS",
        OneOf(
            Ref("DatatypeSegment"),
            Sequence(
                "TABLE",
                Bracketed(Delimited(Ref("ColumnDefinitionSegment"), optional=True)),
            ),
        ),
        Ref("ProcedureDefinitionOptionsGrammar", optional=True),
        Sequence(
            "AS",
            OneOf(
                # Either a foreign programming language UDF...
                Ref("DoubleQuotedUDFBody"),
                Ref("SingleQuotedUDFBody"),
                Ref("DollarQuotedUDFBody"),
                # ...or a SQL scripting body, a DECLARE section followed by
                # its executable BEGIN...END block, or just the block
                Sequence(
                    Ref("ScriptingDeclareStatementSegment"),
                    Ref("DelimiterGrammar"),
                    Ref("ScriptingBlockStatementSegment"),
                ),
                Ref("ScriptingBlockStatementSegment"),
            ),
            optional=True,
        ),
    )


class ProcedureParameterListSegment(ansi.FunctionParameterListGrammar):
    """The parameters for a stored procedure, which may declare a direction."""

    match_grammar: Matchable = Bracketed(
        Delimited(
            Ref("ProcedureParameterGrammar"),
            optional=True,
        ),
    )


class CallWithAnonymousProcedureSegment(BaseSegment):
    """A snowflake anonymous procedure, i.e. `WITH ... AS PROCEDURE ... CALL`.

    https://docs.snowflake.com/en/sql-reference/sql/call-with
    """

    type = "call_with_anonymous_procedure"
    match_grammar = Sequence(
        "WITH",
        Delimited(
            Sequence(
                Ref("FunctionNameSegment"),
                "AS",
                "PROCEDURE",
                Ref("ProcedureParameterListSegment"),
                "RETURNS",
                OneOf(
                    Ref("DatatypeSegment"),
                    Sequence(
                        "TABLE",
                        Bracketed(
                            Delimited(Ref("ColumnDefinitionSegment"), optional=True)
                        ),
                    ),
                ),
                Ref("ProcedureDefinitionOptionsGrammar", optional=True),
                "AS",
                OneOf(
                    Ref("DoubleQuotedUDFBody"),
                    Ref("SingleQuotedUDFBody"),
                    Ref("DollarQuotedUDFBody"),
                    Ref("ScriptingBlockStatementSegment"),
                ),
            ),
        ),
        Ref("CallStatementSegment"),
    )


class AlterProcedureStatementSegment(BaseSegment):
    """A snowflake `ALTER ... PROCEDURE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-procedure.html
    """

    type = "alter_procedure_statement"
    match_grammar = Sequence(
        "ALTER",
        "PROCEDURE",
        Ref("IfExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
        Ref("FunctionParameterListGrammar"),
        OneOf(
            Sequence("RENAME", "TO", Ref("FunctionNameSegment")),
            Sequence("EXECUTE", "AS", Ref("ProcedureCallerGrammar")),
            Sequence(
                OneOf(
                    # eg. SET LOG_LEVEL = WARN
                    Sequence(
                        "SET",
                        OneOf(
                            Ref("TagEqualsSegment", optional=True),
                            Ref("CommentEqualsClauseSegment", optional=True),
                            Ref("LogLevelEqualsSegment", optional=True),
                            Ref("TraceLevelEqualsSegment", optional=True),
                            Ref("MetricLevelEqualsSegment", optional=True),
                            Ref("AutoEventLoggingEqualsSegment", optional=True),
                            Ref(
                                "ExternalAccessIntegrationsEqualsSegment", optional=True
                            ),
                            Ref("SecretsEqualsSegment", optional=True),
                        ),
                    ),
                    # eg. SET LOG_LEVEL = WARN, TRACE_LEVEL = ON_EVENT
                    Sequence(
                        "SET",
                        Delimited(
                            AnyNumberOf(
                                Ref("TagEqualsSegment", optional=True),
                                Ref("CommentEqualsClauseSegment", optional=True),
                                Ref("LogLevelEqualsSegment", optional=True),
                                Ref("TraceLevelEqualsSegment", optional=True),
                                Ref("MetricLevelEqualsSegment", optional=True),
                                Ref("AutoEventLoggingEqualsSegment", optional=True),
                                Ref(
                                    "ExternalAccessIntegrationsEqualsSegment",
                                    optional=True,
                                ),
                                Ref("SecretsEqualsSegment", optional=True),
                            ),
                        ),
                    ),
                ),
            ),
            Sequence(
                "UNSET",
                OneOf(
                    Sequence("TAG", Delimited(Ref("TagReferenceSegment"))), "COMMENT"
                ),
            ),
        ),
    )


class AlterNetworkPolicyStatementSegment(BaseSegment):
    """An ALTER NETWORK POLICY statement.

    As per https://docs.snowflake.com/en/sql-reference/sql/alter-network-policy
    """

    type = "alter_network_policy_statement"

    match_grammar = Sequence(
        "ALTER",
        "NETWORK",
        "POLICY",
        Ref("IfExistsGrammar", optional=True),
        Ref("SingleIdentifierGrammar"),
        OneOf(
            Sequence(
                "SET",
                AnySetOf(
                    Sequence(
                        "ALLOWED_NETWORK_RULE_LIST",
                        Ref("EqualsSegment"),
                        Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
                    ),
                    Sequence(
                        "BLOCKED_NETWORK_RULE_LIST",
                        Ref("EqualsSegment"),
                        Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
                    ),
                    Sequence(
                        "ALLOWED_IP_LIST",
                        Ref("EqualsSegment"),
                        Bracketed(
                            Delimited(Ref("QuotedLiteralSegment"), optional=True)
                        ),
                    ),
                    Sequence(
                        "BLOCKED_IP_LIST",
                        Ref("EqualsSegment"),
                        Bracketed(
                            Delimited(Ref("QuotedLiteralSegment"), optional=True)
                        ),
                    ),
                    Ref("CommentEqualsClauseSegment"),
                ),
            ),
            Sequence(
                "UNSET",
                "COMMENT",
            ),
            Sequence(
                OneOf(
                    "ADD",
                    "REMOVE",
                ),
                OneOf(
                    "ALLOWED_NETWORK_RULE_LIST",
                    "BLOCKED_NETWORK_RULE_LIST",
                ),
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence("RENAME", "TO", Ref("SingleIdentifierGrammar")),
            Sequence("SET", Ref("TagEqualsSegment")),
            Sequence(
                "UNSET",
                "TAG",
                Ref("TagReferenceSegment"),
                AnyNumberOf(
                    Ref("CommaSegment"), Ref("TagReferenceSegment"), optional=True
                ),
            ),
        ),
    )


class ReturnStatementSegment(BaseSegment):
    """A snowflake `RETURN` statement for SQL scripting.

    https://docs.snowflake.com/en/sql-reference/snowflake-scripting/return
    """

    type = "return_statement"
    match_grammar = Sequence(
        "RETURN",
        Ref("ExpressionSegment"),
    )


class ScriptingBlockStatementSegment(BaseSegment):
    """A snowflake `BEGIN ... END` statement for SQL scripting.

    https://docs.snowflake.com/en/sql-reference/snowflake-scripting/begin
    """

    type = "scripting_block_statement"
    match_grammar = Sequence(
        Sequence(
            "BEGIN",
            Indent,
            Ref("StatementSegment"),
        ),
        AnyNumberOf(
            Sequence(
                Ref("DelimiterGrammar"),
                # Exclude ExceptionBlockStatementSegment so that the EXCEPTION
                # section is matched below as a section of this block rather
                # than as one of the statements inside it.
                Ref(
                    "StatementSegment",
                    exclude=Ref("ExceptionBlockStatementSegment"),
                ),
            ),
            terminators=[
                OneOf(
                    Sequence(Ref("DelimiterGrammar"), "END"),
                    # Don't terminate on the "END" of a nested loop or CASE
                    # statement, because those are different expressions.
                    exclude=Sequence(
                        Ref("DelimiterGrammar"),
                        "END",
                        OneOf("FOR", "WHILE", "LOOP", "REPEAT", "CASE"),
                    ),
                ),
            ],
            # NOTE: We can't be greedy because there may be nested loops. This
            # does make understanding any failed parsing loops difficult but I
            # don't think there's an easy way around that.
        ),
        Ref("DelimiterGrammar"),
        Dedent,
        # The EXCEPTION handler is a section of the block and not a statement
        # within it, so it comes after the statement body has been closed and
        # lines up with `BEGIN`.
        # https://docs.snowflake.com/en/sql-reference/snowflake-scripting/exception
        Sequence(
            Ref("ExceptionBlockStatementSegment"),
            Ref("DelimiterGrammar"),
            optional=True,
        ),
        "END",
        reset_terminators=True,
    )


class ScriptingLetStatementSegment(BaseSegment):
    """A snowflake `LET` statement for SQL scripting.

    https://docs.snowflake.com/en/sql-reference/snowflake-scripting/let
    https://docs.snowflake.com/en/developer-guide/snowflake-scripting/variables
    """

    type = "scripting_let_statement"
    match_grammar = OneOf(
        # Initial declaration and assignment
        Sequence(
            "LET",
            Ref("LocalVariableNameSegment"),
            OneOf(
                # Variable assignment
                OneOf(
                    Sequence(
                        Ref("DatatypeSegment"),
                        OneOf("DEFAULT", Ref("WalrusOperatorSegment")),
                        Ref("ExpressionSegment"),
                    ),
                    Sequence(
                        OneOf("DEFAULT", Ref("WalrusOperatorSegment")),
                        Ref("ExpressionSegment"),
                    ),
                ),
                # Cursor assignment
                Sequence(
                    "CURSOR",
                    "FOR",
                    OneOf(Ref("LocalVariableNameSegment"), Ref("SelectableGrammar")),
                ),
                # Resultset assignment
                Sequence(
                    "RESULTSET",
                    Ref("WalrusOperatorSegment"),
                    Bracketed(Ref("SelectableGrammar")),
                ),
            ),
        ),
        # Subsequent assignment, see
        # https://docs.snowflake.com/en/developer-guide/snowflake-scripting/variables
        Sequence(
            Ref("LocalVariableNameSegment"),
            Ref("WalrusOperatorSegment"),
            OneOf(
                # Variable reassigment
                Ref("ExpressionSegment"),
                # Cursors cannot be reassigned
                # no code
                # Resultset reassigment
                Bracketed(Ref("SelectableGrammar")),
            ),
        ),
    )


class CreateFunctionStatementSegment(BaseSegment):
    """A snowflake `CREATE ... FUNCTION` statement for SQL and JavaScript functions.

    https://docs.snowflake.com/en/sql-reference/sql/create-function.html
    """

    type = "create_function_statement"
    match_grammar = Sequence(
        OneOf(
            Sequence(
                "CREATE",
                Ref("AlterOrReplaceGrammar", optional=True),
                OneOf("TEMP", "TEMPORARY", optional=True),
                Sequence("SECURE", optional=True),
                Sequence("AGGREGATE", optional=True),
                "FUNCTION",
                Ref("IfNotExistsGrammar", optional=True),
            ),
            Sequence(
                "DEFINE",
                Sequence("SECURE", optional=True),
                Sequence("AGGREGATE", optional=True),
                "FUNCTION",
            ),
        ),
        Ref("FunctionNameSegment"),
        Ref("FunctionParameterListGrammar"),
        Sequence("COPY", "GRANTS", optional=True),
        "RETURNS",
        OneOf(
            Ref("DatatypeSegment"),
            Sequence("TABLE", Bracketed(Delimited(Ref("ColumnDefinitionSegment")))),
        ),
        AnySetOf(
            Sequence(Ref.keyword("NOT", optional=True), "NULL", optional=True),
            Ref.keyword("MEMOIZABLE", optional=True),
            Sequence(
                "LANGUAGE",
                OneOf("JAVASCRIPT", "SQL", "PYTHON", "JAVA", "SCALA"),
                optional=True,
            ),
            OneOf(
                Sequence("CALLED", "ON", "NULL", "INPUT"),
                Sequence("RETURNS", "NULL", "ON", "NULL", "INPUT"),
                "STRICT",
                optional=True,
            ),
            OneOf("VOLATILE", "IMMUTABLE", optional=True),
            Sequence(
                "RUNTIME_VERSION",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
                optional=True,
            ),
            Ref("CommentEqualsClauseSegment", optional=True),
            Sequence(
                "IMPORTS",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
                optional=True,
            ),
            Sequence(
                "SECRETS",
                Ref("EqualsSegment"),
                Bracketed(
                    Sequence(
                        Delimited(
                            Sequence(
                                Ref("QuotedLiteralSegment"),
                                Ref("EqualsSegment"),
                                AnyNumberOf(
                                    Sequence(
                                        Ref("SingleIdentifierGrammar"),
                                        Ref("DotSegment"),
                                        optional=True,
                                    )
                                ),
                                Ref("SingleIdentifierGrammar"),
                            )
                        )
                    )
                ),
                optional=True,
            ),
            Sequence(
                "EXTERNAL_ACCESS_INTEGRATIONS",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("SingleIdentifierGrammar"))),
                optional=True,
            ),
            Sequence(
                "PACKAGES",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"), optional=True)),
                optional=True,
            ),
            Sequence(
                "HANDLER",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
                optional=True,
            ),
            Sequence(
                "TARGET_PATH",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
                optional=True,
            ),
            Sequence(
                "ARTIFACT_REPOSITORY",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
                optional=True,
            ),
            optional=True,
        ),
        Sequence(
            "AS",
            OneOf(
                # Either a foreign programming language UDF...
                Ref("DoubleQuotedUDFBody"),
                Ref("SingleQuotedUDFBody"),
                Ref("DollarQuotedUDFBody"),
                # ...or a SQL UDF
                Ref("ScriptingBlockStatementSegment"),
            ),
            optional=True,
        ),
    )


class FunctionSignatureParameterListSegment(ansi.FunctionParameterListGrammar):
    """A parameter list referencing a function by its signature.

    Data metric functions are addressed by their TABLE( ... ) typed
    signature in ALTER / DROP FUNCTION and in GRANT / REVOKE, so these
    positions accept it alongside the ordinary parameter forms.

    https://docs.snowflake.com/en/sql-reference/sql/drop-function
    """

    match_grammar: Matchable = Bracketed(
        Delimited(
            OneOf(
                Ref("DataMetricFunctionTableTypeGrammar"),
                Sequence(
                    Ref("ParameterNameSegment"),
                    Ref("DataMetricFunctionTableTypeGrammar"),
                ),
                Ref("FunctionParameterGrammar"),
            ),
            optional=True,
        ),
    )


class DataMetricFunctionParameterListSegment(ansi.FunctionParameterListGrammar):
    """The parameter list of a data metric function.

    Every argument must be named and take a TABLE( ... ) type.

    https://docs.snowflake.com/en/sql-reference/sql/create-data-metric-function
    """

    match_grammar: Matchable = Bracketed(
        Delimited(
            Sequence(
                Ref("ParameterNameSegment"),
                Ref("DataMetricFunctionNamedTableTypeGrammar"),
            ),
        ),
    )


class DataMetricFunctionReturnTypeSegment(BaseSegment):
    """The return type of a data metric function.

    The docs state the data type can only be NUMBER.

    https://docs.snowflake.com/en/sql-reference/sql/create-data-metric-function
    """

    type = "data_type"
    match_grammar: Matchable = StringParser(
        "NUMBER", CodeSegment, type="data_type_identifier"
    )


class CreateDataMetricFunctionStatementSegment(BaseSegment):
    """A `CREATE DATA METRIC FUNCTION` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-data-metric-function
    """

    type = "create_data_metric_function_statement"
    match_grammar = Sequence(
        "CREATE",
        # OR REPLACE and IF NOT EXISTS are mutually exclusive.
        OneOf(
            Sequence(
                Ref("OrReplaceGrammar", optional=True),
                Ref.keyword("SECURE", optional=True),
                "DATA",
                "METRIC",
                "FUNCTION",
            ),
            Sequence(
                Ref.keyword("SECURE", optional=True),
                "DATA",
                "METRIC",
                "FUNCTION",
                Ref("IfNotExistsGrammar"),
            ),
        ),
        Ref("FunctionNameSegment"),
        Ref("DataMetricFunctionParameterListSegment"),
        "RETURNS",
        Ref("DataMetricFunctionReturnTypeSegment"),
        Sequence(Ref.keyword("NOT", optional=True), "NULL", optional=True),
        Sequence("LANGUAGE", "SQL", optional=True),
        Ref("CommentEqualsClauseSegment", optional=True),
        "AS",
        OneOf(
            Ref("DoubleQuotedUDFBody"),
            Ref("SingleQuotedUDFBody"),
            Ref("DollarQuotedUDFBody"),
        ),
    )


class AttachDataMetricFunctionStatementSegment(BaseSegment):
    """An ``ATTACH DATA METRIC FUNCTION`` statement in a DCM project.

    https://docs.snowflake.com/en/user-guide/dcm-projects/dcm-projects-supported-entities#attach-data-metric-function
    """

    type = "attach_data_metric_function_statement"
    match_grammar = Sequence(
        "ATTACH",
        "DATA",
        "METRIC",
        "FUNCTION",
        Ref("FunctionNameSegment"),
        "TO",
        OneOf("TABLE", "VIEW", Sequence("DYNAMIC", "TABLE")),
        Ref("TableReferenceSegment"),
        "ON",
        Bracketed(Delimited(Ref("ColumnReferenceSegment"), optional=True)),
        AnySetOf(
            Sequence(
                "EXPECTATION",
                Delimited(
                    Sequence(
                        Ref("SingleIdentifierGrammar"),
                        Bracketed(Ref("ExpressionSegment")),
                    ),
                ),
            ),
            Sequence("EXECUTE", "AS", "ROLE", Ref("RoleReferenceSegment")),
            optional=True,
        ),
    )


class AlterFunctionStatementSegment(BaseSegment):
    """A snowflake `ALTER ... FUNCTION` and `ALTER ... EXTERNAL FUNCTION` statements.

    NOTE: `ALTER ... EXTERNAL FUNCTION` statements always use the `ALTER ... FUNCTION`
    syntax.

    https://docs.snowflake.com/en/sql-reference/sql/alter-function.html
    https://docs.snowflake.com/en/sql-reference/sql/alter-external-function.html
    """

    type = "alter_function_statement"
    match_grammar = Sequence(
        "ALTER",
        "FUNCTION",
        Ref("IfExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
        Ref("FunctionSignatureParameterListSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("FunctionNameSegment")),
            Sequence(
                "SET",
                OneOf(
                    # eg. SET LOG_LEVEL = WARN
                    Sequence(
                        OneOf(
                            Ref("CommentEqualsClauseSegment"),
                            Ref("LogLevelEqualsSegment", optional=True),
                            Ref("TraceLevelEqualsSegment", optional=True),
                            Ref(
                                "ExternalAccessIntegrationsEqualsSegment", optional=True
                            ),
                            Ref("SecretsEqualsSegment", optional=True),
                            Ref("TagEqualsSegment", optional=True),
                            Sequence(
                                "API_INTEGRATION",
                                Ref("EqualsSegment"),
                                Ref("SingleIdentifierGrammar"),
                            ),
                            Sequence(
                                "HEADERS",
                                Ref("EqualsSegment"),
                                Bracketed(
                                    Delimited(
                                        Sequence(
                                            Ref("SingleQuotedIdentifierSegment"),
                                            Ref("EqualsSegment"),
                                            Ref("SingleQuotedIdentifierSegment"),
                                        ),
                                    ),
                                ),
                            ),
                            Sequence(
                                "CONTEXT_HEADERS",
                                Ref("EqualsSegment"),
                                Bracketed(
                                    Delimited(
                                        Ref("ContextHeadersGrammar"),
                                    ),
                                ),
                            ),
                            Sequence(
                                "MAX_BATCH_ROWS",
                                Ref("EqualsSegment"),
                                Ref("NumericLiteralSegment"),
                            ),
                            Sequence(
                                "COMPRESSION",
                                Ref("EqualsSegment"),
                                Ref("CompressionType"),
                            ),
                            "SECURE",
                            Sequence(
                                OneOf("REQUEST_TRANSLATOR", "RESPONSE_TRANSLATOR"),
                                Ref("EqualsSegment"),
                                Ref("FunctionNameSegment"),
                            ),
                        ),
                    ),
                    # eg. SET LOG_LEVEL = WARN, TRACE_LEVEL = ON_EVENT
                    Sequence(
                        Delimited(
                            AnyNumberOf(
                                Ref("CommentEqualsClauseSegment"),
                                Ref("LogLevelEqualsSegment", optional=True),
                                Ref("TraceLevelEqualsSegment", optional=True),
                                Ref(
                                    "ExternalAccessIntegrationsEqualsSegment",
                                    optional=True,
                                ),
                                Ref("SecretsEqualsSegment", optional=True),
                                Ref("TagEqualsSegment", optional=True),
                                Sequence(
                                    "API_INTEGRATION",
                                    Ref("EqualsSegment"),
                                    Ref("SingleIdentifierGrammar"),
                                ),
                                Sequence(
                                    "HEADERS",
                                    Ref("EqualsSegment"),
                                    Bracketed(
                                        Delimited(
                                            Sequence(
                                                Ref("SingleQuotedIdentifierSegment"),
                                                Ref("EqualsSegment"),
                                                Ref("SingleQuotedIdentifierSegment"),
                                            ),
                                        ),
                                    ),
                                ),
                                Sequence(
                                    "CONTEXT_HEADERS",
                                    Ref("EqualsSegment"),
                                    Bracketed(
                                        Delimited(
                                            Ref("ContextHeadersGrammar"),
                                        ),
                                    ),
                                ),
                                Sequence(
                                    "MAX_BATCH_ROWS",
                                    Ref("EqualsSegment"),
                                    Ref("NumericLiteralSegment"),
                                ),
                                Sequence(
                                    "COMPRESSION",
                                    Ref("EqualsSegment"),
                                    Ref("CompressionType"),
                                ),
                                "SECURE",
                                Sequence(
                                    OneOf("REQUEST_TRANSLATOR", "RESPONSE_TRANSLATOR"),
                                    Ref("EqualsSegment"),
                                    Ref("FunctionNameSegment"),
                                ),
                            ),
                        ),
                    ),
                ),
            ),
            Sequence(
                "UNSET",
                OneOf(
                    "COMMENT",
                    "HEADERS",
                    "CONTEXT_HEADERS",
                    "MAX_BATCH_ROWS",
                    "COMPRESSION",
                    "SECURE",
                    "REQUEST_TRANSLATOR",
                    "RESPONSE_TRANSLATOR",
                    Sequence(
                        "TAG",
                        Ref("TagReferenceSegment"),
                        AnyNumberOf(
                            Ref("CommaSegment"),
                            Ref("TagReferenceSegment"),
                            optional=True,
                        ),
                    ),
                ),
            ),
            Sequence(
                "RENAME",
                "TO",
                Ref("SingleIdentifierGrammar"),
            ),
        ),
    )


class CreateExternalFunctionStatementSegment(BaseSegment):
    """A snowflake `CREATE ... EXTERNAL FUNCTION` statement for API integrations.

    https://docs.snowflake.com/en/sql-reference/sql/create-external-function.html
    """

    type = "create_external_function_statement"
    match_grammar = Sequence(
        "CREATE",
        Ref("AlterOrReplaceGrammar", optional=True),
        Sequence("SECURE", optional=True),
        "EXTERNAL",
        "FUNCTION",
        Ref("FunctionNameSegment"),
        Ref("FunctionParameterListGrammar"),
        "RETURNS",
        Ref("DatatypeSegment"),
        Sequence(Ref.keyword("NOT", optional=True), "NULL", optional=True),
        OneOf(
            Sequence("CALLED", "ON", "NULL", "INPUT"),
            Sequence("RETURNS", "NULL", "ON", "NULL", "INPUT"),
            "STRICT",
            optional=True,
        ),
        OneOf("VOLATILE", "IMMUTABLE", optional=True),
        Ref("CommentEqualsClauseSegment", optional=True),
        "API_INTEGRATION",
        Ref("EqualsSegment"),
        Ref("SingleIdentifierGrammar"),
        Sequence(
            "HEADERS",
            Ref("EqualsSegment"),
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("SingleQuotedIdentifierSegment"),
                        Ref("EqualsSegment"),
                        Ref("SingleQuotedIdentifierSegment"),
                    ),
                ),
            ),
            optional=True,
        ),
        Sequence(
            "CONTEXT_HEADERS",
            Ref("EqualsSegment"),
            Bracketed(
                Delimited(
                    Ref("ContextHeadersGrammar"),
                ),
            ),
            optional=True,
        ),
        Sequence(
            "MAX_BATCH_ROWS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "COMPRESSION",
            Ref("EqualsSegment"),
            Ref("CompressionType"),
            optional=True,
        ),
        Sequence(
            "REQUEST_TRANSLATOR",
            Ref("EqualsSegment"),
            Ref("FunctionNameSegment"),
            optional=True,
        ),
        Sequence(
            "RESPONSE_TRANSLATOR",
            Ref("EqualsSegment"),
            Ref("FunctionNameSegment"),
            optional=True,
        ),
        "AS",
        Ref("SingleQuotedIdentifierSegment"),
    )


class WarehouseObjectPropertiesSegment(BaseSegment):
    """A snowflake Warehouse Object Properties segment.

    https://docs.snowflake.com/en/sql-reference/sql/create-warehouse.html
    https://docs.snowflake.com/en/sql-reference/sql/alter-warehouse.html

    Note: comments are handled separately so not incorrectly marked as
    warehouse object.
    """

    type = "warehouse_object_properties"

    match_grammar = AnySetOf(
        Sequence(
            "WAREHOUSE_TYPE",
            Ref("EqualsSegment"),
            Ref("WarehouseType"),
        ),
        Sequence(
            "WAREHOUSE_SIZE",
            Ref("EqualsSegment"),
            Ref("WarehouseSize"),
        ),
        Sequence(
            "RESOURCE_CONSTRAINT",
            Ref("EqualsSegment"),
            Ref("ResourceConstraint"),
        ),
        Sequence(
            "WAIT_FOR_COMPLETION",
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
        ),
        Sequence(
            "MAX_CLUSTER_COUNT",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "MIN_CLUSTER_COUNT",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "SCALING_POLICY",
            Ref("EqualsSegment"),
            Ref("ScalingPolicy"),
        ),
        Sequence(
            "AUTO_SUSPEND",
            Ref("EqualsSegment"),
            OneOf(
                Ref("NumericLiteralSegment"),
                "NULL",
            ),
        ),
        Sequence(
            "AUTO_RESUME",
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
        ),
        Sequence(
            "GENERATION",
            Ref("EqualsSegment"),
            Ref("WarehouseGeneration"),
        ),
        Sequence(
            "INITIALLY_SUSPENDED",
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
        ),
        Sequence(
            "RESOURCE_MONITOR",
            Ref("EqualsSegment"),
            OneOf(
                Ref("NakedIdentifierSegment"),
                Ref("QuotedIdentifierSegment"),
                Ref("QuotedLiteralSegment"),
            ),
        ),
        Sequence(
            "ENABLE_QUERY_ACCELERATION",
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
        ),
        Sequence(
            "QUERY_ACCELERATION_MAX_SCALE_FACTOR",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
    )


class WarehouseObjectParamsSegment(BaseSegment):
    """A snowflake Warehouse Object Param segment.

    https://docs.snowflake.com/en/sql-reference/sql/create-warehouse.html
    https://docs.snowflake.com/en/sql-reference/sql/alter-warehouse.html
    """

    type = "warehouse_object_properties"

    match_grammar = AnySetOf(
        Sequence(
            "MAX_CONCURRENCY_LEVEL",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "STATEMENT_QUEUED_TIMEOUT_IN_SECONDS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "STATEMENT_TIMEOUT_IN_SECONDS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
    )


class InlineConstraintPropertiesSegment(BaseSegment):
    """In Line CONSTRAINT clause for CREATE TABLE or ALTER TABLE command.

    https://docs.snowflake.com/sql-reference/sql/create-table-constraint#syntax-for-inline-constraints
    """

    type = "constraint_properties_segment"
    match_grammar = Sequence(
        Sequence(
            "CONSTRAINT",
            Ref("SingleIdentifierGrammar"),
            optional=True,
        ),
        OneOf(
            Sequence(
                OneOf(
                    Ref("PrimaryKeyGrammar"),
                    Ref("UniqueKeyGrammar"),
                ),
                Bracketed(
                    Delimited(
                        Ref("ColumnReferenceSegment"),
                    ),
                    # For use in CREATE TABLE as a part of
                    # ColumnDefinitionSegment.ColumnConstraintSegment
                    optional=True,
                ),
            ),
            Sequence(
                Sequence(
                    Ref("ForeignKeyGrammar"),
                ),
                "REFERENCES",
                Ref("TableReferenceSegment"),
                Bracketed(
                    Delimited(
                        Ref("ColumnReferenceSegment"),
                    ),
                ),
                Ref("ForeignKeyConstraintGrammar", optional=True),
            ),
        ),
        Ref("InlineConstraintGrammar", optional=True),
    )


class OutOfLineConstraintPropertiesSegment(BaseSegment):
    """Our of Line CONSTRAINT clause for CREATE TABLE or ALTER TABLE command.

    https://docs.snowflake.com/sql-reference/sql/create-table-constraint#syntax-for-out-of-line-constraints
    """

    type = "constraint_properties_segment"
    match_grammar = Sequence(
        Sequence(
            "CONSTRAINT",
            Ref("SingleIdentifierGrammar"),
            optional=True,
        ),
        OneOf(
            Sequence(
                OneOf(
                    Ref("PrimaryKeyGrammar"),
                    Ref("UniqueKeyGrammar"),
                ),
                Bracketed(
                    Delimited(
                        Ref("ColumnReferenceSegment"),
                    ),
                    # For use in CREATE TABLE as a part of
                    # ColumnDefinitionSegment.ColumnConstraintSegment
                    optional=True,
                ),
            ),
            Sequence(
                Sequence(
                    Ref("ForeignKeyGrammar"),
                    Bracketed(
                        Delimited(
                            Ref("ColumnReferenceSegment"),
                        ),
                    ),
                ),
                "REFERENCES",
                Ref("TableReferenceSegment"),
                Bracketed(
                    Delimited(
                        Ref("ColumnReferenceSegment"),
                    ),
                    optional=True,
                ),
                Ref("ForeignKeyConstraintGrammar", optional=True),
            ),
            # outoflineCH
            Sequence(
                "CHECK",
                Bracketed(Ref("ExpressionSegment")),
            ),
        ),
        Ref("InlineConstraintGrammar", optional=True),
    )


class OutOfLineIndexPropertiesSegment(BaseSegment):
    """Out of Line INDEX clause for CREATE HYBRID TABLE command.

    https://docs.snowflake.com/en/sql-reference/sql/create-hybrid-table#syntax
    """

    type = "index_properties_segment"
    match_grammar = Sequence(
        "INDEX",
        Ref("SingleIdentifierGrammar"),
        Bracketed(
            Delimited(
                Ref("ColumnReferenceSegment"),
            ),
        ),
        Sequence(
            "INCLUDE",
            Bracketed(
                Delimited(
                    Ref("ColumnReferenceSegment"),
                ),
            ),
            optional=True,
        ),
    )


class ColumnConstraintSegment(ansi.ColumnConstraintSegment):
    """A column option; each CREATE TABLE column can have 0 or more.

    https://docs.snowflake.com/en/sql-reference/sql/create-table.html
    """

    match_grammar: Matchable = AnySetOf(
        Ref("CollateGrammar"),
        Sequence(
            "DEFAULT",
            Ref("ExpressionSegment"),
        ),
        Sequence(
            OneOf("AUTOINCREMENT", "IDENTITY"),
            OneOf(
                Bracketed(Delimited(Ref("NumericLiteralSegment"))),
                Sequence(
                    "START",
                    Ref("NumericLiteralSegment"),
                    "INCREMENT",
                    Ref("NumericLiteralSegment"),
                ),
                optional=True,
            ),
            Ref("OrderNoOrderGrammar", optional=True),
        ),
        Sequence(Ref.keyword("NOT", optional=True), "NULL"),  # NOT NULL or NULL
        Sequence(
            Sequence("WITH", optional=True),
            "MASKING",
            "POLICY",
            Ref("FunctionNameSegment"),
            Sequence(
                "USING",
                Bracketed(
                    Delimited(
                        OneOf(
                            Ref("ColumnReferenceSegment"),
                            Ref("ExpressionSegment"),
                        )
                    ),
                ),
                optional=True,
            ),
        ),
        Ref("ProjectionPolicyGrammar"),
        Ref("TagBracketedEqualsSegment", optional=True),
        Ref("InlineConstraintPropertiesSegment"),
        Sequence("DEFAULT", Ref("QuotedLiteralSegment")),
        Sequence("CHECK", Bracketed(Ref("ExpressionSegment"))),
        Sequence(  # DEFAULT <value>
            "DEFAULT",
            OneOf(
                Ref("LiteralGrammar"),
                Ref("FunctionSegment"),
                # ?? Ref('IntervalExpressionSegment')
            ),
        ),
        Sequence(  # REFERENCES reftable [ ( refcolumn) ]
            "REFERENCES",
            Ref("ColumnReferenceSegment"),
            # Foreign columns making up FOREIGN KEY constraint
            Ref("BracketedColumnReferenceListGrammar", optional=True),
            Ref("ForeignKeyConstraintGrammar", optional=True),
            Ref("InlineConstraintGrammar", optional=True),
        ),
    )


class CopyOptionsSegment(BaseSegment):
    """A Snowflake CopyOptions statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-table.html
    https://docs.snowflake.com/en/sql-reference/sql/copy-into-location.html
    https://docs.snowflake.com/en/sql-reference/sql/copy-into-table.html
    """

    type = "copy_options"

    _copy_options_matchables = [
        Sequence("ON_ERROR", Ref("EqualsSegment"), Ref("CopyOptionOnErrorSegment")),
        Sequence("SIZE_LIMIT", Ref("EqualsSegment"), Ref("NumericLiteralSegment")),
        Sequence("PURGE", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
        Sequence(
            "RETURN_FAILED_ONLY", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")
        ),
        Sequence(
            "MATCH_BY_COLUMN_NAME",
            Ref("EqualsSegment"),
            OneOf(
                "CASE_SENSITIVE",
                "CASE_INSENSITIVE",
                "NONE",
                Ref("QuotedLiteralSegment"),
            ),
        ),
        Sequence(
            "INCLUDE_METADATA",
            Ref("EqualsSegment"),
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("SingleIdentifierGrammar"),
                        Ref("EqualsSegment"),
                        OneOf(
                            "METADATA$FILENAME",
                            "METADATA$FILE_ROW_NUMBER",
                            "METADATA$FILE_CONTENT_KEY",
                            "METADATA$FILE_LAST_MODIFIED",
                            "METADATA$START_SCAN_TIME",
                        ),
                    ),
                )
            ),
        ),
        Sequence("ENFORCE_LENGTH", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
        Sequence("TRUNCATECOLUMNS", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
        Sequence("FORCE", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
        Sequence("OVERWRITE", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
        Sequence("SINGLE", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
        Sequence("MAX_FILE_SIZE", Ref("EqualsSegment"), Ref("NumericLiteralSegment")),
        Sequence(
            "INCLUDE_QUERY_ID", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")
        ),
        Sequence("DETAILED_OUTPUT", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
        Sequence(
            "LOAD_UNCERTAIN_FILES", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")
        ),
    ]

    match_grammar = AnySetOf(*_copy_options_matchables)


class CreateSchemaStatementSegment(ansi.CreateSchemaStatementSegment):
    """A `CREATE SCHEMA` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-schema.html
    """

    type = "create_schema_statement"
    match_grammar = Sequence(
        OneOf(
            Sequence(
                "CREATE",
                Ref("AlterOrReplaceGrammar", optional=True),
                Ref("TemporaryTransientGrammar", optional=True),
                "SCHEMA",
                Ref("IfNotExistsGrammar", optional=True),
            ),
            Sequence("DEFINE", "SCHEMA"),
        ),
        Ref("SchemaReferenceSegment"),
        Sequence("WITH", "MANAGED", "ACCESS", optional=True),
        Ref("SchemaObjectParamsSegment", optional=True),
        Ref("TagBracketedEqualsSegment", optional=True),
    )


class AlterRoleStatementSegment(BaseSegment):
    """An `ALTER ROLE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-role.html
    """

    type = "alter_role_statement"
    match_grammar = Sequence(
        "ALTER",
        "ROLE",
        Ref("IfExistsGrammar", optional=True),
        Ref("RoleReferenceSegment"),
        OneOf(
            Sequence(
                "SET",
                OneOf(
                    Ref("RoleReferenceSegment"),
                    Ref("TagEqualsSegment"),
                    Ref("CommentEqualsClauseSegment"),
                ),
            ),
            Sequence(
                "UNSET",
                OneOf(
                    Ref("RoleReferenceSegment"),
                    Sequence("TAG", Delimited(Ref("TagReferenceSegment"))),
                    Sequence("COMMENT"),
                ),
            ),
            Sequence(
                "RENAME",
                "TO",
                OneOf(
                    Ref("RoleReferenceSegment"),
                ),
            ),
        ),
    )


class AlterDatabaseRoleStatementSegment(BaseSegment):
    """An `ALTER DATABASE ROLE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-database-role
    """

    type = "alter_database_role_statement"

    match_grammar = Sequence(
        "ALTER",
        "DATABASE",
        "ROLE",
        Ref("IfExistsGrammar", optional=True),
        Ref("DatabaseRoleReferenceSegment"),
        OneOf(
            Sequence(
                "SET",
                OneOf(
                    Ref("TagEqualsSegment"),
                    Ref("CommentEqualsClauseSegment"),
                ),
            ),
            Sequence(
                "UNSET",
                OneOf(
                    Sequence("TAG", Delimited(Ref("TagReferenceSegment"))),
                    Sequence("COMMENT"),
                ),
            ),
            Sequence(
                "RENAME",
                "TO",
                Ref("DatabaseRoleReferenceSegment"),
            ),
        ),
    )


class AlterApplicationRoleStatementSegment(BaseSegment):
    """An `ALTER APPLICATION ROLE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-application-role
    """

    type = "alter_application_role_statement"

    match_grammar = Sequence(
        "ALTER",
        "APPLICATION",
        "ROLE",
        Ref("IfExistsGrammar", optional=True),
        Ref("ApplicationRoleReferenceSegment"),
        OneOf(
            Sequence(
                "SET",
                Ref("CommentEqualsClauseSegment"),
            ),
            Sequence(
                "UNSET",
                Sequence("COMMENT"),
            ),
            Sequence(
                "RENAME",
                "TO",
                Ref("ApplicationRoleReferenceSegment"),
            ),
        ),
    )


class DropDatabaseRoleStatementSegment(BaseSegment):
    """A `DROP DATABASE ROLE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/drop-database-role
    """

    type = "drop_database_role_statement"

    match_grammar = Sequence(
        "DROP",
        "DATABASE",
        "ROLE",
        Ref("IfExistsGrammar", optional=True),
        Ref("DatabaseRoleReferenceSegment"),
    )


class DropApplicationRoleStatementSegment(BaseSegment):
    """A `DROP APPLICATION ROLE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/drop-application-role
    """

    type = "drop_application_role_statement"

    match_grammar = Sequence(
        "DROP",
        "APPLICATION",
        "ROLE",
        Ref("IfExistsGrammar", optional=True),
        Ref("ApplicationRoleReferenceSegment"),
    )


class CreateSequenceStatementSegment(BaseSegment):
    """A `CREATE SEQUENCE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-sequence
    """

    type = "create_sequence_statement"
    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "SEQUENCE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("SequenceReferenceSegment"),
        Sequence("WITH", optional=True),
        Sequence(
            "START",
            Sequence("WITH", optional=True),
            Ref("EqualsSegment", optional=True),
            Ref("IntegerSegment"),
            optional=True,
        ),
        Sequence(
            "INCREMENT",
            Sequence("BY", optional=True),
            Ref("EqualsSegment", optional=True),
            Ref("IntegerSegment"),
            optional=True,
        ),
        Ref("OrderNoOrderGrammar", optional=True),
        Ref("CommentEqualsClauseSegment", optional=True),
    )


class AlterSequenceStatementSegment(BaseSegment):
    """An `ALTER SEQUENCE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-sequence
    """

    type = "alter_sequence_statement"
    match_grammar = Sequence(
        "ALTER",
        "SEQUENCE",
        Ref("IfExistsGrammar", optional=True),
        Ref("SequenceReferenceSegment"),
        Sequence(
            Sequence("SET", optional=True),
            AnySetOf(
                Sequence(
                    "INCREMENT",
                    Sequence("BY", optional=True),
                    Ref("EqualsSegment", optional=True),
                    Ref("IntegerSegment"),
                    optional=True,
                ),
                Ref("OrderNoOrderGrammar", optional=True),
                Ref("CommentEqualsClauseSegment"),
            ),
            optional=True,
        ),
        Sequence("UNSET", "COMMENT", optional=True),
        Sequence("RENAME", "TO", Ref("SequenceReferenceSegment"), optional=True),
    )


class AlterSchemaStatementSegment(BaseSegment):
    """An `ALTER SCHEMA` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-schema.html

    """

    type = "alter_schema_statement"
    match_grammar = Sequence(
        "ALTER",
        "SCHEMA",
        Ref("IfExistsGrammar", optional=True),
        Ref("SchemaReferenceSegment"),
        OneOf(
            Sequence(
                "RENAME",
                "TO",
                Ref("SchemaReferenceSegment"),
            ),
            Sequence(
                "SWAP",
                "WITH",
                Ref("SchemaReferenceSegment"),
            ),
            Sequence(
                "SET",
                OneOf(Ref("SchemaObjectParamsSegment"), Ref("TagEqualsSegment")),
            ),
            Sequence(
                "UNSET",
                OneOf(
                    Delimited(
                        "DATA_RETENTION_TIME_IN_DAYS",
                        "MAX_DATA_EXTENSION_TIME_IN_DAYS",
                        "DEFAULT_DDL_COLLATION",
                        "COMMENT",
                        "ROW_TIMESTAMP_DEFAULT",
                        "LOG_LEVEL",
                        "TRACE_LEVEL",
                    ),
                    Sequence("TAG", Delimited(Ref("TagReferenceSegment"))),
                ),
            ),
            Sequence(OneOf("ENABLE", "DISABLE"), Sequence("MANAGED", "ACCESS")),
        ),
    )


class SchemaObjectParamsSegment(BaseSegment):
    """A Snowflake Schema Object Param segment.

    https://docs.snowflake.com/en/sql-reference/sql/create-schema.html
    https://docs.snowflake.com/en/sql-reference/sql/alter-schema.html
    """

    type = "schema_object_properties"

    match_grammar = AnySetOf(
        Sequence(
            "DATA_RETENTION_TIME_IN_DAYS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "MAX_DATA_EXTENSION_TIME_IN_DAYS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "DEFAULT_DDL_COLLATION",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
        ),
        Sequence(
            "ROW_TIMESTAMP_DEFAULT",
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
        ),
        Ref("LogLevelEqualsSegment"),
        Ref("TraceLevelEqualsSegment"),
        Ref("CommentEqualsClauseSegment"),
    )


class CreateEventTableStatementSegment(BaseSegment):
    """A `CREATE EVENT TABLE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-event-table
    """

    type = "create_event_table_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Sequence("EVENT", "TABLE"),
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        AnySetOf(
            Sequence(
                "CLUSTER",
                "BY",
                OneOf(
                    Ref("FunctionSegment"),
                    Bracketed(Delimited(Ref("ExpressionSegment"))),
                ),
            ),
            Sequence(
                "DATA_RETENTION_TIME_IN_DAYS",
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
            ),
            Sequence(
                "MAX_DATA_EXTENSION_TIME_IN_DAYS",
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
            ),
            Sequence(
                "CHANGE_TRACKING",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
            Sequence(
                "DEFAULT_DDL_COLLATION",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "COPY",
                "GRANTS",
            ),
            Sequence(
                Ref.keyword("WITH", optional=True),
                "ROW",
                "ACCESS",
                "POLICY",
                Ref("ObjectReferenceSegment"),
                "ON",
                Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
            ),
            Sequence(
                Ref.keyword("WITH", optional=True),
                Ref("CommentEqualsClauseSegment"),
            ),
            Ref("TagBracketedEqualsSegment"),
            Ref("ContactBracketedGrammar"),
            optional=True,
        ),
    )


class DynamicTableOptionsSegment(BaseSegment):
    """A Snowflake Dynamic Table Options segment.

    https://docs.snowflake.com/en/sql-reference/sql/create-dynamic-table
    """

    type = "dynamic_table_options"

    match_grammar = Sequence(
        AnySetOf(
            Sequence(
                "TARGET_LAG",
                Ref("EqualsSegment"),
                Ref("DynamicTableTargetLagSegment"),
                optional=True,
            ),
            Sequence(
                "REFRESH_MODE",
                Ref("EqualsSegment"),
                Ref("RefreshModeType"),
                optional=True,
            ),
            Sequence(
                "INITIALIZE",
                Ref("EqualsSegment"),
                Ref("InitializeType"),
                optional=True,
            ),
            Sequence(
                "INITIALIZATION_WAREHOUSE",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
                optional=True,
            ),
            Sequence(
                "WAREHOUSE",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
                optional=True,
            ),
            Sequence(
                "CLUSTER",
                "BY",
                Delimited(Ref("ExpressionSegment")),
                optional=True,
            ),
            Sequence(
                "BASE_LOCATION",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
                optional=True,
            ),
            Sequence(
                "CATALOG",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
                optional=True,
            ),
            Sequence(
                "EXTERNAL_VOLUME",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
                optional=True,
            ),
            Sequence(
                "DATA_RETENTION_TIME_IN_DAYS",
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
                optional=True,
            ),
            Sequence(
                "MAX_DATA_EXTENSION_TIME_IN_DAYS",
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
                optional=True,
            ),
            Ref("DataMetricScheduleGrammar", optional=True),
            Sequence(
                Ref.keyword("WITH", optional=True),
                "ROW",
                "ACCESS",
                "POLICY",
                Ref("ObjectReferenceSegment"),
                "ON",
                Bracketed(
                    Delimited(Ref("ColumnReferenceSegment")),
                ),
                optional=True,
            ),
            Ref("TagBracketedEqualsSegment", optional=True),
            Sequence(
                "REQUIRE",
                "USER",
                optional=True,
            ),
            Sequence(
                "SCHEDULER",
                Ref("EqualsSegment"),
                OneOf("DISABLE", "ENABLE"),
                optional=True,
            ),
            Ref("FrozenWhereGrammar", optional=True),
            Ref("ExecuteAsUserGrammar", optional=True),
            Sequence(
                "ROW_TIMESTAMP",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
                optional=True,
            ),
            Sequence(
                "BACKFILL",
                "FROM",
                Ref("ObjectReferenceSegment"),
                optional=True,
            ),
            Sequence(
                "START",
                "AT",
                Bracketed(
                    OneOf("STREAM", "TIMESTAMP", "STATEMENT", "OFFSET"),
                    Ref("ParameterAssignerSegment"),
                    Ref("ExpressionSegment"),
                    parse_mode=ParseMode.GREEDY,
                ),
                optional=True,
            ),
        ),
    )


class IcebergTableOptionsSegment(BaseSegment):
    """A Snowflake Iceberg Table Options segment.

    https://docs.snowflake.com/en/sql-reference/sql/create-iceberg-table
    """

    type = "iceberg_table_options"

    match_grammar = AnySetOf(
        Sequence(
            "EXTERNAL_VOLUME",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "CATALOG",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "CATALOG_TABLE_NAME",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "CATALOG_NAMESPACE",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "REPLACE_INVALID_CHARACTERS",
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
            optional=True,
        ),
        Sequence(
            "AUTO_REFRESH",
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
            optional=True,
        ),
        Sequence(
            "METADATA_FILE_PATH",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "BASE_LOCATION",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "TARGET_FILE_SIZE",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "PATH_LAYOUT",
            Ref("EqualsSegment"),
            OneOf("FLAT", "HIERARCHICAL"),
            optional=True,
        ),
        Sequence(
            "ICEBERG_VERSION",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "PARTITION",
            "BY",
            Bracketed(Delimited(Ref("ExpressionSegment"))),
            optional=True,
        ),
    )


class CreateTableStatementSegment(ansi.CreateTableStatementSegment):
    """A `CREATE TABLE` statement.

    A lot more options than ANSI
    https://docs.snowflake.com/en/sql-reference/sql/create-table.html
    https://docs.snowflake.com/en/sql-reference/sql/create-dynamic-table
    """

    match_grammar: Matchable = Sequence(
        OneOf(
            Sequence(
                "CREATE",
                Ref("AlterOrReplaceGrammar", optional=True),
                OneOf(
                    "TRANSIENT",
                    # READ ONLY is only valid for temporary tables cloning
                    # another table, so it requires the TEMP keyword.
                    Sequence(
                        OneOf("LOCAL", "GLOBAL", optional=True),
                        OneOf("TEMP", "TEMPORARY"),
                        Ref.keyword("VOLATILE", optional=True),
                        Sequence("READ", "ONLY", optional=True),
                    ),
                    Ref("TemporaryGrammar"),
                    optional=True,
                ),
                Ref.keyword("DYNAMIC", optional=True),
                Ref.keyword("HYBRID", optional=True),
                Ref.keyword("ICEBERG", optional=True),
                Ref.keyword("INTERACTIVE", optional=True),
                "TABLE",
                Ref("IfNotExistsGrammar", optional=True),
            ),
            Sequence(
                "DEFINE",
                Ref.keyword("DYNAMIC", optional=True),
                "TABLE",
            ),
        ),
        Ref("TableReferenceSegment"),
        # Columns and comment syntax:
        AnySetOf(
            Sequence(
                Bracketed(
                    Delimited(
                        Sequence(
                            OneOf(
                                Ref("OutOfLineConstraintPropertiesSegment"),
                                Ref("OutOfLineIndexPropertiesSegment"),
                                Ref("ColumnDefinitionSegment"),
                                Ref("SingleIdentifierGrammar"),
                                Sequence(
                                    Ref("SingleIdentifierGrammar"),
                                    Ref("DatatypeSegment"),
                                    Bracketed(
                                        Anything(), optional=True
                                    ),  # For types like VARCHAR(100)
                                    Sequence("GENERATED", "ALWAYS", optional=True),
                                    "AS",
                                    OptionallyBracketed(
                                        Ref("ExpressionSegment"),
                                    ),
                                    Ref.keyword("VIRTUAL", optional=True),
                                ),
                            ),
                            Ref("TagBracketedEqualsSegment", optional=True),
                            Ref("CommentClauseSegment", optional=True),
                        ),
                    ),
                ),
                optional=True,
            ),
            Sequence(
                "CLUSTER",
                "BY",
                OneOf(
                    Ref("FunctionSegment"),
                    Bracketed(Delimited(Ref("ExpressionSegment"))),
                ),
                optional=True,
            ),
            Sequence(
                "STAGE_FILE_FORMAT",
                Ref("EqualsSegment"),
                Ref("FileFormatSegment"),
                optional=True,
            ),
            Sequence(
                "STAGE_COPY_OPTIONS",
                Ref("EqualsSegment"),
                Bracketed(Ref("CopyOptionsSegment")),
                optional=True,
            ),
            Sequence(
                "DATA_RETENTION_TIME_IN_DAYS",
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
                optional=True,
            ),
            Sequence(
                "MAX_DATA_EXTENSION_TIME_IN_DAYS",
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
                optional=True,
            ),
            Sequence(
                "CHANGE_TRACKING",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
                optional=True,
            ),
            Sequence(
                "ENABLE_SCHEMA_EVOLUTION",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
                optional=True,
            ),
            Sequence(
                "ERROR_LOGGING",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
                optional=True,
            ),
            Sequence(
                "ROW_TIMESTAMP",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
                optional=True,
            ),
            Sequence(
                "DEFAULT_DDL_COLLATION",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
                optional=True,
            ),
            Sequence(
                "ICEBERG_DEFAULT_DDL_COLLATION",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
                optional=True,
            ),
            Sequence(
                "COPY",
                "GRANTS",
                optional=True,
            ),
            Ref("CopyTagsGrammar", optional=True),
            Sequence(
                Sequence("WITH", optional=True),
                "ROW",
                "ACCESS",
                "POLICY",
                Ref("ObjectReferenceSegment"),
                "ON",
                Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                optional=True,
            ),
            Ref("AggregationPolicyGrammar", optional=True),
            Ref("JoinPolicyGrammar", optional=True),
            Ref("StorageLifecyclePolicyGrammar", optional=True),
            Ref("ContactBracketedGrammar", optional=True),
            Ref("IcebergTableOptionsSegment", optional=True),
            Ref("DynamicTableOptionsSegment", optional=True),
            Ref("TagBracketedEqualsSegment", optional=True),
            Ref("CommentEqualsClauseSegment", optional=True),
            OneOf(
                # Create AS syntax:
                Sequence(
                    Ref("DynamicTableOptionsSegment", optional=True),
                    "AS",
                    OptionallyBracketed(Ref("SelectableGrammar")),
                ),
                # Dynamic tables may define their refresh with a DML statement
                # instead of a query.
                Sequence(
                    Ref("DynamicTableOptionsSegment", optional=True),
                    "REFRESH",
                    "USING",
                    # The refresh definition must be a DML statement.
                    Bracketed(
                        OneOf(
                            Ref("InsertStatementSegment"),
                            Ref("MergeStatementSegment"),
                            Ref("UpdateStatementSegment"),
                            Ref("DeleteStatementSegment"),
                        ),
                    ),
                ),
                # Create like syntax
                Sequence("LIKE", Ref("TableReferenceSegment")),
                # Create clone syntax
                Sequence(
                    "CLONE",
                    Ref("TableReferenceSegment"),
                ),
                Sequence("USING", "TEMPLATE", Ref("SelectableGrammar")),
                optional=True,
            ),
        ),
    )


class CreateAlertSegment(BaseSegment):
    """A snowflake `CREATE ALERT` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-alert
    """

    type = "create_alert_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "ALERT",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Indent,
        Ref("TagBracketedEqualsSegment", optional=True),
        AnySetOf(
            Sequence(
                "SCHEDULE",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "WAREHOUSE",
                Ref("EqualsSegment"),
                Ref("ObjectReferenceSegment"),
            ),
            Ref("CommentEqualsClauseSegment"),
            Sequence(
                "CONFIG",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "RUNBOOK",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "SUSPEND_ALERT_AFTER_NUM_FAILURES",
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
            ),
        ),
        Dedent,
        "IF",
        Bracketed(Ref("AlertConditionSegment")),
        "THEN",
        Indent,
        Ref("StatementSegment"),
        Dedent,
    )


class AlertConditionSegment(BaseSegment):
    """The `EXISTS ( <condition> )` condition of a snowflake alert.

    Used by both `CREATE ALERT ... IF( EXISTS( ... ))` and
    `ALTER ALERT ... MODIFY CONDITION EXISTS( ... )`.

    https://docs.snowflake.com/en/sql-reference/sql/create-alert
    """

    type = "alert_condition"

    match_grammar = Sequence(
        "EXISTS",
        # The condition must be a statement which returns rows: the docs allow
        # SELECT, SHOW and CALL. A scalar expression such as `EXISTS (1)` is
        # not valid.
        Bracketed(
            OneOf(
                Ref("SelectableGrammar"),
                Ref("ShowStatementSegment"),
                Ref("CallStatementSegment"),
            )
        ),
    )


class AlterAlertSegment(BaseSegment):
    """A snowflake `ALTER ALERT` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-alert
    """

    type = "alter_alert_statement"

    match_grammar = Sequence(
        "ALTER",
        "ALERT",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            "RESUME",
            "SUSPEND",
            Sequence("SET", Ref("TagEqualsSegment")),
            Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
            Sequence(
                "SET",
                AnySetOf(
                    Sequence(
                        "WAREHOUSE",
                        Ref("EqualsSegment"),
                        Ref("ObjectReferenceSegment"),
                    ),
                    Sequence(
                        "SCHEDULE",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Ref("CommentEqualsClauseSegment"),
                    Sequence(
                        "CONFIG",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "RUNBOOK",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "SUSPEND_ALERT_AFTER_NUM_FAILURES",
                        Ref("EqualsSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                    # `SET` must assign at least one property; a bare
                    # `ALTER ALERT <name> SET;` is not valid.
                    min_times=1,
                ),
            ),
            Sequence(
                "UNSET",
                # NOTE: `SCHEDULE` is settable but not unsettable, so it is
                # deliberately absent here.
                Delimited(
                    "WAREHOUSE",
                    "COMMENT",
                    "CONFIG",
                    "RUNBOOK",
                    "SUSPEND_ALERT_AFTER_NUM_FAILURES",
                ),
            ),
            Sequence("MODIFY", "CONDITION", Ref("AlertConditionSegment")),
            Sequence("MODIFY", "ACTION", Ref("StatementSegment")),
        ),
    )


class CreateTaskSegment(BaseSegment):
    """A snowflake `CREATE TASK` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-task.html
    """

    type = "create_task_statement"

    _task_definition = Sequence(
        Ref("ObjectReferenceSegment"),
        Indent,
        # https://docs.snowflake.com/en/sql-reference/sql/create-task#optional-parameters
        Ref("TagBracketedEqualsSegment", optional=True),
        Sequence(
            "WITH",
            "CONTACT",
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("PurposeGrammar"),
                        Ref("EqualsSegment"),
                        Ref("ObjectReferenceSegment"),
                    )
                )
            ),
            optional=True,
        ),
        AnyNumberOf(
            OneOf(
                Sequence(
                    "WAREHOUSE",
                    Ref("EqualsSegment"),
                    OneOf(
                        Ref("ObjectReferenceSegment"),
                        Ref("ReferencedVariableNameSegment"),
                    ),
                ),
                Sequence(
                    "USER_TASK_MANAGED_INITIAL_WAREHOUSE_SIZE",
                    Ref("EqualsSegment"),
                    Ref("WarehouseSize"),
                ),
            ),
            Sequence(
                "SCHEDULE",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("ReferencedVariableNameSegment"),
                ),
            ),
            Sequence(
                "ALLOW_OVERLAPPING_EXECUTION",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
            Sequence(
                "USER_TASK_TIMEOUT_MS",
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
            ),
            Sequence(
                "OVERLAP_POLICY",
                Ref("EqualsSegment"),
                OneOf("NO_OVERLAP", "ALLOW_CHILD_OVERLAP", "ALLOW_ALL_OVERLAP"),
            ),
            Ref("TaskIdentifierValuedParameterGrammar"),
            Delimited(
                Sequence(
                    Ref("ParameterNameSegment"),
                    Ref("EqualsSegment"),
                    OneOf(
                        Ref("BooleanLiteralGrammar"),
                        Ref("QuotedLiteralSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                ),
            ),
            Sequence(
                "COPY",
                "GRANTS",
            ),
            Ref("CommentEqualsClauseSegment"),
            Ref("LogLevelEqualsSegment"),
        ),
        Sequence(
            "AFTER",
            Delimited(Ref("ObjectReferenceSegment")),
            optional=True,
        ),
        Sequence(
            "EXECUTE",
            "AS",
            "USER",
            Ref("ObjectReferenceSegment"),
            optional=True,
        ),
        Dedent,
        Sequence(
            "WHEN",
            Indent,
            Ref("TaskExpressionSegment"),
            Dedent,
            optional=True,
        ),
    )

    match_grammar = Sequence(
        OneOf(
            Sequence(
                "CREATE",
                Ref("AlterOrReplaceGrammar", optional=True),
                "TASK",
                Ref("IfNotExistsGrammar", optional=True),
                _task_definition,
            ),
            Sequence(
                "DEFINE",
                "TASK",
                _task_definition,
                OneOf("STARTED", "SUSPENDED", optional=True),
            ),
        ),
        Ref.keyword("AS"),
        Indent,
        OneOf(
            Sequence(
                Ref("ScriptingDeclareStatementSegment"),
                Ref("DelimiterGrammar"),
                Ref("ScriptingBlockStatementSegment"),
            ),
            Ref("StatementSegment"),
        ),
        Dedent,
    )


class TaskExpressionSegment(BaseSegment):
    """Expressions for WHEN clause in TASK.

    e.g. "SYSTEM$STREAM_HAS_DATA('MYSTREAM')"

    """

    type = "snowflake_task_expression_segment"
    match_grammar = Sequence(
        Delimited(
            OneOf(
                Ref("ExpressionSegment"),
                Sequence(
                    Ref("SystemFunctionName"),
                    Bracketed(Ref("QuotedLiteralSegment")),
                ),
            ),
            delimiter=OneOf(Ref("BooleanBinaryOperatorGrammar")),
        )
    )


class CreateStatementSegment(BaseSegment):
    """A snowflake `CREATE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create.html
    """

    type = "create_statement"

    match_grammar = Sequence(
        "CREATE",
        OneOf(
            Sequence(
                Ref("OrReplaceGrammar", optional=True),
                OneOf(
                    Sequence("NETWORK", "POLICY"),
                    Sequence("NETWORK", "RULE"),
                    Sequence("RESOURCE", "MONITOR"),
                    Sequence("API", "INTEGRATION"),
                    Sequence("NOTIFICATION", "INTEGRATION"),
                    Sequence("SECURITY", "INTEGRATION"),
                    Sequence("STORAGE", "INTEGRATION"),
                    Sequence("CATALOG", "INTEGRATION"),
                    Sequence("MATERIALIZED", "VIEW"),
                    Sequence("MASKING", "POLICY"),
                    "PIPE",
                    "SEQUENCE",
                ),
            ),
            Sequence(
                # Object types Snowflake supports for CREATE OR ALTER as well
                # as CREATE OR REPLACE — see
                # https://docs.snowflake.com/en/sql-reference/sql/create-or-alter
                Ref("AlterOrReplaceGrammar", optional=True),
                OneOf(
                    "WAREHOUSE",
                    "DATABASE",
                    "TAG",
                    "SHARE",
                    Sequence("EXTERNAL", "FUNCTION"),
                ),
            ),
        ),
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        # Next set are Notification Integration statements
        # https://docs.snowflake.com/en/sql-reference/sql/create-api-integration.html
        AnySetOf(
            Sequence(
                "API_PROVIDER",
                Ref("EqualsSegment"),
                OneOf(
                    "AWS_API_GATEWAY",
                    "AWS_PRIVATE_API_GATEWAY",
                    "AWS_GOV_API_GATEWAY",
                    "AWS_GOV_PRIVATE_API_GATEWAY",
                    "AZURE_API_MANAGEMENT",
                    "GOOGLE_API_GATEWAY",
                    "GIT_HTTPS_API",
                ),
            ),
            Sequence(
                "API_ALLOWED_PREFIXES",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
            Sequence(
                "API_BLOCKED_PREFIXES",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
            Sequence("API_KEY", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
            Sequence("ENABLED", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
            # AWS specific params:
            Sequence(
                "API_AWS_ROLE_ARN", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")
            ),
            # Azure specific params:
            Sequence(
                "AZURE_TENANT_ID", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")
            ),
            Sequence(
                "AZURE_AD_APPLICATION_ID",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            # GCP specific params:
            Sequence(
                "GOOGLE_AUDIENCE", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")
            ),
            # Git specific params:
            Sequence(
                "ALLOWED_AUTHENTICATION_SECRETS",
                Ref("EqualsSegment"),
                Bracketed(
                    OneOf(
                        "ALL",
                        "NONE",
                        Delimited(
                            Ref("QuotedLiteralSegment"),
                        ),
                    )
                ),
            ),
        ),
        # Next set are Notification Integration statements
        # https://docs.snowflake.com/en/sql-reference/sql/create-notification-integration.html
        AnySetOf(
            Sequence("TYPE", Ref("EqualsSegment"), "QUEUE"),
            Sequence("ENABLED", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
            Sequence(
                "NOTIFICATION_PROVIDER",
                Ref("EqualsSegment"),
                OneOf(
                    "AWS_SNS",
                    "AZURE_EVENT_GRID",
                    "GCP_PUBSUB",
                    "AZURE_STORAGE_QUEUE",
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            # AWS specific params:
            Sequence(
                "AWS_SNS_TOPIC_ARN",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "AWS_SNS_ROLE_ARN",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            # Azure specific params:
            Sequence(
                "AZURE_TENANT_ID", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")
            ),
            OneOf(
                Sequence(
                    "AZURE_STORAGE_QUEUE_PRIMARY_URI",
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
                Sequence(
                    "AZURE_EVENT_GRID_TOPIC_ENDPOINT",
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            # GCP specific params:
            OneOf(
                Sequence(
                    "GCP_PUBSUB_SUBSCRIPTION_NAME",
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
                Sequence(
                    "GCP_PUBSUB_TOPIC_NAME",
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "DIRECTION",
                Ref("EqualsSegment"),
                "OUTBOUND",
                optional=True,
            ),
            Ref("CommentEqualsClauseSegment"),
            # For tags
            Ref("TagAllowedValuesGrammar"),
            Ref("TagPropagationGrammar"),
            # For network policy
            Sequence(
                "ALLOWED_IP_LIST",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"), optional=True)),
            ),
            # For network policy
            Sequence(
                "BLOCKED_IP_LIST",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"), optional=True)),
            ),
            Sequence(
                "ALLOWED_NETWORK_RULE_LIST",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
            Sequence(
                "BLOCKED_NETWORK_RULE_LIST",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
        ),
        # Next set are Storage Integration statements
        # https://docs.snowflake.com/en/sql-reference/sql/create-storage-integration.html
        AnySetOf(
            Sequence("TYPE", Ref("EqualsSegment"), "EXTERNAL_STAGE"),
            Sequence("ENABLED", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
            Sequence(
                "STORAGE_PROVIDER",
                Ref("EqualsSegment"),
                OneOf("S3", "AZURE", "GCS", Ref("QuotedLiteralSegment")),
            ),
            # Azure specific params:
            Sequence(
                "AZURE_TENANT_ID", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")
            ),
            # AWS specific params:
            Sequence(
                "STORAGE_AWS_ROLE_ARN",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "STORAGE_AWS_OBJECT_ACL",
                Ref("EqualsSegment"),
                StringParser("'bucket-owner-full-control'", LiteralSegment),
            ),
            Sequence(
                "STORAGE_ALLOWED_LOCATIONS",
                Ref("EqualsSegment"),
                OneOf(
                    Bracketed(
                        Delimited(
                            OneOf(
                                Ref("S3Path"),
                                Ref("GCSPath"),
                                Ref("AzureBlobStoragePath"),
                            )
                        )
                    ),
                    Bracketed(
                        Ref("QuotedStarSegment"),
                    ),
                ),
            ),
            Sequence(
                "STORAGE_BLOCKED_LOCATIONS",
                Ref("EqualsSegment"),
                Bracketed(
                    Delimited(
                        OneOf(
                            Ref("S3Path"),
                            Ref("GCSPath"),
                            Ref("AzureBlobStoragePath"),
                        )
                    )
                ),
            ),
            Ref("CommentEqualsClauseSegment"),
            Sequence(
                "USE_PRIVATELINK_ENDPOINT",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
        ),
        # Next set are Catalog Integration statements
        # https://docs.snowflake.com/en/sql-reference/sql/create-catalog-integration
        AnySetOf(
            Sequence(
                "CATALOG_SOURCE",
                Ref("EqualsSegment"),
                OneOf("GLUE", "POLARIS", "ICEBERG_REST", "OBJECT_STORE"),
            ),
            Sequence(
                "TABLE_FORMAT",
                Ref("EqualsSegment"),
                OneOf("ICEBERG", "DELTA", "ICEBERG_REST", "OBJECT_STORE"),
            ),
            Sequence(
                "CATALOG_NAMESPACE",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence("ENABLED", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
            Sequence(
                "REFRESH_INTERVAL_SECONDS",
                Ref("EqualsSegment"),
                Ref("LiteralSegment"),
            ),
            Ref("CommentEqualsClauseSegment"),
            # AWS Glue specific params:
            Sequence(
                OneOf("GLUE_AWS_ROLE_ARN"),
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                OneOf("GLUE_CATALOG_ID"),
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                OneOf("GLUE_REGION"),
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            # Apache Iceberg REST & Snowflake Open Catalog specific params:
            Sequence(
                "REST_CONFIG",
                Ref("EqualsSegment"),
                Bracketed(
                    AnySetOf(
                        Sequence(
                            "CATALOG_URI",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "CATALOG_NAME",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "PREFIX", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")
                        ),
                        Sequence(
                            "CATALOG_API_TYPE",
                            Ref("EqualsSegment"),
                            OneOf(
                                "PUBLIC",
                                "AWS_API_GATEWAY",
                                "AWS_PRIVATE_API_GATEWAY",
                                "AWS_GLUE",
                            ),
                        ),
                    )
                ),
            ),
            Sequence(
                "REST_AUTHENTICATION",
                Ref("EqualsSegment"),
                Bracketed(
                    OneOf(
                        # OAuth
                        AnySetOf(
                            Sequence("TYPE", Ref("EqualsSegment"), "OAUTH"),
                            Sequence(
                                "OAUTH_TOKEN_URI",
                                Ref("EqualsSegment"),
                                Ref("QuotedLiteralSegment"),
                            ),
                            Sequence(
                                "OAUTH_CLIENT_ID",
                                Ref("EqualsSegment"),
                                Ref("QuotedLiteralSegment"),
                            ),
                            Sequence(
                                "OAUTH_CLIENT_SECRET",
                                Ref("EqualsSegment"),
                                Ref("QuotedLiteralSegment"),
                            ),
                            Sequence(
                                "OAUTH_ALLOWED_SCOPES",
                                Ref("EqualsSegment"),
                                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
                            ),
                        ),
                        Sequence(
                            Sequence("TYPE", Ref("EqualsSegment"), "BEARER"),
                            Sequence(
                                "BEARER_TOKEN",
                                Ref("EqualsSegment"),
                                Ref("QuotedLiteralSegment"),
                            ),
                        ),
                        AnySetOf(
                            Sequence("TYPE", Ref("EqualsSegment"), "SIGV4"),
                            Sequence(
                                "SIGV4_IAM_ROLE",
                                Ref("EqualsSegment"),
                                Ref("QuotedLiteralSegment"),
                            ),
                            Sequence(
                                "SIGV4_SIGNING_REGION",
                                Ref("EqualsSegment"),
                                Ref("QuotedLiteralSegment"),
                            ),
                            Sequence(
                                "SIGV4_EXTERNAL_ID",
                                Ref("EqualsSegment"),
                                Ref("QuotedLiteralSegment"),
                            ),
                        ),
                    )
                ),
            ),
        ),
        # Next set are Pipe statements
        # https://docs.snowflake.com/en/sql-reference/sql/create-pipe.html
        Ref("PipePropertiesGrammar", optional=True),
        # Next are WAREHOUSE options
        # https://docs.snowflake.com/en/sql-reference/sql/create-warehouse.html
        Sequence(
            Sequence("WITH", optional=True),
            AnyNumberOf(
                Ref("WarehouseObjectPropertiesSegment"),
                Ref("CommentEqualsClauseSegment"),
                Ref("WarehouseObjectParamsSegment"),
            ),
            Ref("TagBracketedEqualsSegment", optional=True),
            # Object parameters can follow the TAG clause.
            Ref("WarehouseObjectParamsSegment", optional=True),
            optional=True,
        ),
        # CREATE NETWORK RULE
        # https://docs.snowflake.com/en/sql-reference/sql/create-network-rule
        AnySetOf(
            Sequence(
                "TYPE",
                Ref("EqualsSegment"),
                OneOf(
                    "IPV4",
                    "AWSVPCEID",
                    "AZURELINKID",
                    "HOST_PORT",
                    "PRIVATE_HOST_PORT",
                ),
            ),
            Sequence(
                "VALUE_LIST",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
            Sequence(
                "MODE",
                Ref("EqualsSegment"),
                OneOf(
                    "INGRESS",
                    "INTERNAL_STAGE",
                    "EGRESS",
                ),
            ),
        ),
        Ref("CommentEqualsClauseSegment", optional=True),
        Ref.keyword("AS", optional=True),
        OneOf(
            Ref("SelectStatementSegment"),
            Sequence(
                Ref("FunctionContentsSegment"),
                "RETURNS",
                Ref("DatatypeSegment"),
                Ref("FunctionAssignerSegment"),
                Ref("ExpressionSegment"),
                Ref(
                    "CommentEqualsClauseSegment",
                    optional=True,
                ),
                optional=True,
            ),
            Ref("CopyIntoTableStatementSegment"),
            optional=True,
        ),
    )


class DefineStatementSegment(BaseSegment):
    """A snowflake `DEFINE` statement (specific to DCM projects)."""

    type = "define_statement"

    match_grammar = Sequence(
        "DEFINE",
        OneOf(
            Sequence(
                "TAG",
            ),
            Sequence(
                OneOf("WAREHOUSE", "DATABASE"),
            ),
        ),
        Ref("ObjectReferenceSegment"),
        # Next are WAREHOUSE options
        # https://docs.snowflake.com/en/sql-reference/sql/create-warehouse.html
        Sequence(
            Sequence("WITH", optional=True),
            AnyNumberOf(
                Ref("WarehouseObjectPropertiesSegment"),
                Ref("CommentEqualsClauseSegment"),
                Ref("WarehouseObjectParamsSegment"),
            ),
            Ref("TagBracketedEqualsSegment", optional=True),
            # Object parameters can follow the TAG clause.
            Ref("WarehouseObjectParamsSegment", optional=True),
            optional=True,
        ),
        Sequence(
            "ALLOWED_VALUES",
            Delimited(
                Ref("QuotedLiteralSegment"),
            ),
            optional=True,
        ),
        Ref("CommentEqualsClauseSegment", optional=True),
    )


class CreateMcpServerStatementSegment(BaseSegment):
    """A Snowflake `CREATE MCP SERVER` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-mcp-server
    """

    type = "create_mcp_server_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "MCP",
        "SERVER",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        "FROM",
        "SPECIFICATION",
        Ref("DollarQuotedLiteralSegment"),
    )


class CreateDbtProjectStatementSegment(BaseSegment):
    """A Snowflake `CREATE DBT PROJECT` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-dbt-project
    """

    type = "create_dbt_project_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "DBT",
        "PROJECT",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Sequence(
            "FROM",
            # A stage path (eg. @my_db.my_schema.my_stage, as the Snowflake CLI
            # sends it) or a quoted source location.
            OneOf(Ref("StagePath"), Ref("QuotedLiteralSegment")),
            optional=True,
        ),
        AnySetOf(
            Ref("CommentEqualsClauseSegment"),
            Sequence(
                "DBT_VERSION",
                Ref("EqualsSegment"),
                OneOf(Ref("NumericLiteralSegment"), Ref("QuotedLiteralSegment")),
            ),
            Sequence(
                "DEFAULT_TARGET",
                Ref("EqualsSegment"),
                OneOf(Ref("ObjectReferenceSegment"), Ref("QuotedLiteralSegment")),
            ),
            Ref("ExternalAccessIntegrationsEqualsSegment"),
            Sequence("GIT_COMMIT", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
            Sequence("GIT_BRANCH", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
            Sequence("GIT_URL", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
        ),
    )


class AlterDbtProjectStatementSegment(BaseSegment):
    """A Snowflake `ALTER DBT PROJECT` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-dbt-project
    """

    type = "alter_dbt_project_statement"

    match_grammar = Sequence(
        "ALTER",
        "DBT",
        "PROJECT",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            # eg. ADD VERSION FROM @my_stage GIT_COMMIT = '3f2a1c9'
            Sequence(
                "ADD",
                "VERSION",
                "FROM",
                OneOf(Ref("StagePath"), Ref("QuotedLiteralSegment")),
                AnySetOf(
                    Sequence(
                        "GIT_COMMIT",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "GIT_BRANCH",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "GIT_URL",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                ),
            ),
            # eg. SET DBT_VERSION = '1.12.3'
            Sequence(
                "SET",
                "DBT_VERSION",
                Ref("EqualsSegment"),
                OneOf(Ref("NumericLiteralSegment"), Ref("QuotedLiteralSegment")),
            ),
        ),
    )


class ExecuteDbtProjectStatementSegment(BaseSegment):
    """A Snowflake `EXECUTE DBT PROJECT` statement.

    https://docs.snowflake.com/en/sql-reference/sql/execute-dbt-project
    """

    type = "execute_dbt_project_statement"

    match_grammar = Sequence(
        "EXECUTE",
        "DBT",
        "PROJECT",
        Ref("IfExistsGrammar", optional=True),
        OneOf(
            Sequence("FROM", "WORKSPACE", Ref("ObjectReferenceSegment")),
            Ref("ObjectReferenceSegment"),
        ),
        Sequence(
            "ARGS",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "DBT_VERSION",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Ref("ExternalAccessIntegrationsEqualsSegment", optional=True),
        Sequence(
            "ENVIRONMENT",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "ENV_VARS",
            Ref("EqualsSegment"),
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("QuotedLiteralSegment"),
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                ),
            ),
            optional=True,
        ),
        Sequence(
            "IMPORTS",
            Ref("EqualsSegment"),
            Bracketed(
                Delimited(
                    Sequence(
                        OneOf(
                            Ref("QuotedLiteralSegment"),
                            Ref("FunctionSegment"),
                        ),
                        Sequence(
                            "AS",
                            Ref("QuotedLiteralSegment"),
                            optional=True,
                        ),
                    ),
                ),
            ),
            optional=True,
        ),
        Sequence(
            "WRITEBACK",
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
            optional=True,
        ),
        Sequence(
            "PROJECT_ROOT",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
    )


class CreateDcmProjectStatementSegment(BaseSegment):
    """A Snowflake `CREATE DCM PROJECT` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-dcm-project
    """

    type = "create_dcm_project_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "DCM",
        "PROJECT",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Sequence(
            "LOG_LEVEL",
            Ref("EqualsSegment"),
            OneOf("DEBUG", "INFO", "WARN", "ERROR"),
            optional=True,
        ),
        Ref("CommentEqualsClauseSegment", optional=True),
    )


class CreateUserSegment(BaseSegment):
    """A snowflake `CREATE USER` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-user.html
    """

    type = "create_user_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "USER",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Indent,
        AnyNumberOf(
            Sequence(
                "PASSWORD",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "LOGIN_NAME",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "DISPLAY_NAME",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "FIRST_NAME",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "MIDDLE_NAME",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "LAST_NAME",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "EMAIL",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "MUST_CHANGE_PASSWORD",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
            Sequence(
                "DISABLED",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
            Ref("WorkloadIdentityPropertyGrammar"),
            Sequence(
                "DAYS_TO_EXPIRY",
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
            ),
            Sequence(
                "MINS_TO_UNLOCK",
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
            ),
            Sequence(
                "DEFAULT_WAREHOUSE",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "DEFAULT_NAMESPACE",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "DEFAULT_ROLE",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "DEFAULT_SECONDARY_ROLES",
                Ref("EqualsSegment"),
                # An empty list (i.e. `()`) is valid and disables
                # secondary roles for the user.
                Bracketed(Ref("QuotedLiteralSegment", optional=True)),
            ),
            Sequence(
                "MINS_TO_BYPASS_MFA",
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
            ),
            Sequence(
                "RSA_PUBLIC_KEY",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "RSA_PUBLIC_KEY_2",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "TYPE",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Ref("CommentEqualsClauseSegment"),
            # Object and session parameters, e.g. `ABORT_DETACHED_QUERY = FALSE`.
            # The set of parameters is open-ended, so any name is accepted, as in
            # `ALTER USER ... SET`. Spaces, commas or newlines may separate them.
            # This must stay a single assignment, listed last: a run of them
            # would outmatch, and so replace, the specific properties above.
            Sequence(
                Ref("CommaSegment", optional=True),
                Ref("ParameterNameSegment"),
                Ref("EqualsSegment"),
                OneOf(Ref("LiteralGrammar"), Ref("ObjectReferenceSegment")),
            ),
        ),
        Dedent,
    )


class CreateViewStatementSegment(ansi.CreateViewStatementSegment):
    """A `CREATE VIEW` statement, specifically for Snowflake's dialect.

    https://docs.snowflake.com/en/sql-reference/sql/create-view.html
    """

    match_grammar = Sequence(
        OneOf(
            Sequence(
                "CREATE",
                Ref("AlterOrReplaceGrammar", optional=True),
                AnySetOf(
                    "SECURE",
                    # INTERACTIVE is only valid for materialized views.
                    "INTERACTIVE",
                ),
                # RECURSIVE follows the temporary keywords in the documented
                # syntax, but is also accepted before them. The two positions
                # are exclusive so the keyword cannot appear twice.
                OneOf(
                    Sequence("RECURSIVE", Ref("TemporaryGrammar", optional=True)),
                    Sequence(
                        OneOf("LOCAL", "GLOBAL", optional=True),
                        OneOf(
                            Sequence(
                                OneOf("TEMP", "TEMPORARY"),
                                Ref.keyword("VOLATILE", optional=True),
                            ),
                            "VOLATILE",
                        ),
                        Ref.keyword("RECURSIVE", optional=True),
                    ),
                    optional=True,
                ),
                Sequence("MATERIALIZED", optional=True),
                "VIEW",
                Ref("IfNotExistsGrammar", optional=True),
            ),
            Sequence(
                "DEFINE",
                AnySetOf(
                    "SECURE",
                    "RECURSIVE",
                    "INTERACTIVE",
                ),
                Sequence("MATERIALIZED", optional=True),
                "VIEW",
            ),
        ),
        Ref("TableReferenceSegment"),
        AnySetOf(
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("ColumnReferenceSegment"),
                        Sequence(
                            Ref.keyword("WITH", optional=True),
                            "MASKING",
                            "POLICY",
                            Ref("FunctionNameSegment"),
                            Sequence(
                                "USING",
                                Bracketed(
                                    Delimited(
                                        OneOf(
                                            Ref("ColumnReferenceSegment"),
                                            Ref("ExpressionSegment"),
                                        )
                                    ),
                                ),
                                optional=True,
                            ),
                            optional=True,
                        ),
                        Ref("ProjectionPolicyGrammar", optional=True),
                        Ref("TagBracketedEqualsSegment", optional=True),
                        Ref("CommentClauseSegment", optional=True),
                    ),
                ),
            ),
            Sequence(
                Ref.keyword("WITH", optional=True),
                "ROW",
                "ACCESS",
                "POLICY",
                Ref("ObjectReferenceSegment"),
                "ON",
                Bracketed(
                    Delimited(Ref("ColumnReferenceSegment")),
                ),
            ),
            Ref("AggregationPolicyGrammar"),
            Ref("JoinPolicyGrammar"),
            Ref("ContactBracketedGrammar"),
            Ref("CopyTagsGrammar"),
            Ref("TagBracketedEqualsSegment"),
            Sequence(
                "CHANGE_TRACKING",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
            # CLUSTER BY is only valid for materialized views, and it
            # requires the parenthesised expression list.
            Sequence(
                "CLUSTER",
                "BY",
                Bracketed(Delimited(Ref("ExpressionSegment"))),
            ),
            Sequence("COPY", "GRANTS"),
            Ref("CommentEqualsClauseSegment"),
            Ref("DataMetricScheduleGrammar"),
        ),
        "AS",
        OptionallyBracketed(Ref("SelectableGrammar")),
    )


class AlterViewStatementSegment(BaseSegment):
    """An `ALTER VIEW` statement, specifically for Snowflake's dialect.

    https://docs.snowflake.com/en/sql-reference/sql/alter-view.html
    """

    type = "alter_view_statement"

    match_grammar = Sequence(
        "ALTER",
        "VIEW",
        Ref("IfExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence(
                "RENAME",
                "TO",
                Ref("TableReferenceSegment"),
            ),
            Ref("CommentEqualsClauseSegment"),
            Sequence("SET", Ref("TagEqualsSegment")),
            Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
            # ALTER VIEW ... SET <view_property> [ <view_property> ... ]
            Sequence(
                "SET",
                AnySetOf(
                    "SECURE",
                    Sequence(
                        "CHANGE_TRACKING",
                        Ref("EqualsSegment"),
                        Ref("BooleanLiteralGrammar"),
                    ),
                    Sequence(
                        "CONTACT",
                        Delimited(
                            Sequence(
                                Ref("PurposeGrammar"),
                                Ref("EqualsSegment"),
                                Ref("ObjectReferenceSegment"),
                            ),
                        ),
                    ),
                    Ref("CommentEqualsClauseSegment"),
                    Sequence(
                        "DATA_METRIC_SCHEDULE",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    min_times=1,
                ),
            ),
            Sequence(
                "UNSET",
                Delimited(
                    "SECURE",
                    "COMMENT",
                    "DATA_METRIC_SCHEDULE",
                    Sequence("CONTACT", Ref("PurposeGrammar")),
                    Sequence("DCM", "PROJECT"),
                ),
            ),
            # Aggregation and join policies
            Ref("AggregationPolicyActionGrammar"),
            Ref("JoinPolicyActionGrammar"),
            Sequence("DROP", "ALL", "ROW", "ACCESS", "POLICIES"),
            Ref("DataMetricFunctionActionSegment"),
            Delimited(
                Sequence(
                    "ADD",
                    "ROW",
                    "ACCESS",
                    "POLICY",
                    Ref("FunctionNameSegment"),
                    "ON",
                    Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                ),
                Sequence(
                    "DROP",
                    "ROW",
                    "ACCESS",
                    "POLICY",
                    Ref("FunctionNameSegment"),
                ),
            ),
            Sequence(
                OneOf("ALTER", "MODIFY"),
                OneOf(
                    Delimited(
                        Sequence(
                            Ref.keyword("COLUMN", optional=True),
                            Ref("ColumnReferenceSegment"),
                            OneOf(
                                Ref("MaskingPolicyActionGrammar"),
                                Ref("ProjectionPolicyActionGrammar"),
                                Sequence("SET", Ref("TagEqualsSegment")),
                            ),
                        ),
                        Sequence(
                            "COLUMN",
                            Ref("ColumnReferenceSegment"),
                            "UNSET",
                            "TAG",
                            Delimited(Ref("TagReferenceSegment")),
                        ),
                    ),
                ),
            ),
        ),
    )


class AlterMaterializedViewStatementSegment(BaseSegment):
    """An `ALTER MATERIALIZED VIEW` statement, specifically for Snowflake's dialect.

    https://docs.snowflake.com/en/sql-reference/sql/alter-materialized-view.html
    """

    type = "alter_materialized_view_statement"

    match_grammar = Sequence(
        "ALTER",
        "MATERIALIZED",
        "VIEW",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("TableReferenceSegment")),
            Sequence("CLUSTER", "BY", Delimited(Ref("ExpressionSegment"))),
            Sequence("DROP", "CLUSTERING", "KEY"),
            Sequence("SUSPEND", "RECLUSTER"),
            Sequence("RESUME", "RECLUSTER"),
            "SUSPEND",
            "RESUME",
            Sequence(
                "SET",
                AnySetOf(
                    "SECURE",
                    Ref("CommentEqualsClauseSegment"),
                    Ref("TagEqualsSegment"),
                    Sequence(
                        "CONTACT",
                        Delimited(
                            Sequence(
                                Ref("PurposeGrammar"),
                                Ref("EqualsSegment"),
                                Ref("ObjectReferenceSegment"),
                            ),
                        ),
                    ),
                    Sequence(
                        "DATA_METRIC_SCHEDULE",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    min_times=1,
                ),
            ),
            Sequence(
                "UNSET",
                Delimited(
                    "SECURE",
                    "COMMENT",
                    "DATA_METRIC_SCHEDULE",
                    Sequence("TAG", Delimited(Ref("TagReferenceSegment"))),
                    Sequence("CONTACT", Ref("PurposeGrammar")),
                ),
            ),
        ),
    )


class CreateFileFormatSegment(BaseSegment):
    """A snowflake `CREATE FILE FORMAT` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-file-format.html
    """

    type = "create_file_format_segment"
    match_grammar = Sequence(
        OneOf(
            Sequence(
                "CREATE",
                Ref("AlterOrReplaceGrammar", optional=True),
                Sequence("FILE", "FORMAT"),
                Ref("IfNotExistsGrammar", optional=True),
            ),
            # DCM projects support DEFINE FILE FORMAT:
            # https://docs.snowflake.com/en/user-guide/dcm-projects/dcm-projects-supported-entities
            Sequence("DEFINE", "FILE", "FORMAT"),
        ),
        Ref("ObjectReferenceSegment"),
        Indent,
        # TYPE = <FILE_FORMAT> is included in below parameter segments.
        # It is valid syntax to have TYPE = <FILE_FORMAT> after other parameters.
        OneOf(
            Ref("CsvFileFormatTypeParameters"),
            Ref("JsonFileFormatTypeParameters"),
            Ref("AvroFileFormatTypeParameters"),
            Ref("OrcFileFormatTypeParameters"),
            Ref("ParquetFileFormatTypeParameters"),
            Ref("XmlFileFormatTypeParameters"),
        ),
        Sequence(
            # Use a Sequence and include an optional CommaSegment here.
            # This allows a preceding comma when above parameters are delimited.
            Ref("CommaSegment", optional=True),
            Ref("CommentEqualsClauseSegment"),
            optional=True,
        ),
        Dedent,
    )


class AlterFileFormatSegment(BaseSegment):
    """A snowflake `Alter FILE FORMAT` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-file-format.html
    """

    type = "alter_file_format_segment"
    match_grammar = Sequence(
        "ALTER",
        Sequence("FILE", "FORMAT"),
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence(
                "SET",
                Indent,
                OneOf(
                    Ref("CsvFileFormatTypeParameters"),
                    Ref("JsonFileFormatTypeParameters"),
                    Ref("AvroFileFormatTypeParameters"),
                    Ref("OrcFileFormatTypeParameters"),
                    Ref("ParquetFileFormatTypeParameters"),
                    Ref("XmlFileFormatTypeParameters"),
                ),
                Sequence(
                    # Use a Sequence and include an optional CommaSegment here.
                    # This allows a preceding comma when above parameters are delimited.
                    Ref("CommaSegment", optional=True),
                    Ref("CommentEqualsClauseSegment"),
                    optional=True,
                ),
                Dedent,
            ),
        ),
    )


class CsvFileFormatTypeParameters(BaseSegment):
    """A Snowflake File Format Type Options segment for CSV.

    https://docs.snowflake.com/en/sql-reference/sql/create-file-format.html
    """

    type = "csv_file_format_type_parameters"

    match_grammar = OptionallyDelimited(
        Sequence(
            "TYPE",
            Ref("EqualsSegment"),
            OneOf(
                StringParser(
                    "'CSV'",
                    CodeSegment,
                    type="file_type",
                ),
                StringParser(
                    "CSV",
                    CodeSegment,
                    type="file_type",
                ),
            ),
        ),
        Sequence(
            "COMPRESSION",
            Ref("EqualsSegment"),
            Ref("CompressionType"),
        ),
        Sequence(
            "MULTI_LINE",
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
        ),
        Sequence("FILE_EXTENSION", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
        Sequence(
            "SKIP_HEADER",
            Ref("EqualsSegment"),
            Ref("IntegerSegment"),
        ),
        Sequence(
            OneOf(
                "DATE_FORMAT",
                "TIME_FORMAT",
                "TIMESTAMP_FORMAT",
            ),
            Ref("EqualsSegment"),
            OneOf("AUTO", Ref("QuotedLiteralSegment")),
        ),
        Sequence("BINARY_FORMAT", Ref("EqualsSegment"), OneOf("HEX", "BASE64", "UTF8")),
        Sequence(
            OneOf(
                "RECORD_DELIMITER",
                "FIELD_DELIMITER",
                "ESCAPE",
                "ESCAPE_UNENCLOSED_FIELD",
                "FIELD_OPTIONALLY_ENCLOSED_BY",
            ),
            Ref("EqualsSegment"),
            OneOf("NONE", Ref("QuotedLiteralSegment")),
        ),
        Sequence(
            "NULL_IF",
            Ref("EqualsSegment"),
            Bracketed(Delimited(Ref("QuotedLiteralSegment"), optional=True)),
        ),
        Sequence(
            OneOf(
                "SKIP_BLANK_LINES",
                "ERROR_ON_COLUMN_COUNT_MISMATCH",
                "REPLACE_INVALID_CHARACTERS",
                "VALIDATE_UTF8",
                "EMPTY_FIELD_AS_NULL",
                "SKIP_BYTE_ORDER_MARK",
                "TRIM_SPACE",
                "PARSE_HEADER",
            ),
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
        ),
        Sequence(
            "ENCODING",
            Ref("EqualsSegment"),
            OneOf(
                "UTF8",
                Ref("QuotedLiteralSegment"),
            ),
        ),
    )


class JsonFileFormatTypeParameters(BaseSegment):
    """A Snowflake File Format Type Options segment for JSON.

    https://docs.snowflake.com/en/sql-reference/sql/create-file-format.html
    """

    type = "json_file_format_type_parameters"

    match_grammar = OptionallyDelimited(
        Sequence(
            "TYPE",
            Ref("EqualsSegment"),
            OneOf(
                StringParser(
                    "'JSON'",
                    CodeSegment,
                    type="file_type",
                ),
                StringParser(
                    "JSON",
                    CodeSegment,
                    type="file_type",
                ),
            ),
        ),
        Sequence(
            "COMPRESSION",
            Ref("EqualsSegment"),
            Ref("CompressionType"),
        ),
        Sequence(
            OneOf(
                "DATE_FORMAT",
                "TIME_FORMAT",
                "TIMESTAMP_FORMAT",
            ),
            Ref("EqualsSegment"),
            OneOf(Ref("QuotedLiteralSegment"), "AUTO"),
        ),
        Sequence("BINARY_FORMAT", Ref("EqualsSegment"), OneOf("HEX", "BASE64", "UTF8")),
        Sequence(
            "NULL_IF",
            Ref("EqualsSegment"),
            Bracketed(Delimited(Ref("QuotedLiteralSegment"), optional=True)),
        ),
        Sequence("FILE_EXTENSION", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
        Sequence(
            OneOf(
                "TRIM_SPACE",
                "ENABLE_OCTAL",
                "ALLOW_DUPLICATE",
                "STRIP_OUTER_ARRAY",
                "STRIP_NULL_VALUES",
                "REPLACE_INVALID_CHARACTERS",
                "IGNORE_UTF8_ERRORS",
                "SKIP_BYTE_ORDER_MARK",
            ),
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
        ),
    )


class AvroFileFormatTypeParameters(BaseSegment):
    """A Snowflake File Format Type Options segment for AVRO.

    https://docs.snowflake.com/en/sql-reference/sql/create-file-format.html
    """

    type = "avro_file_format_type_parameters"

    match_grammar = OptionallyDelimited(
        Sequence(
            "TYPE",
            Ref("EqualsSegment"),
            OneOf(
                StringParser(
                    "'AVRO'",
                    CodeSegment,
                    type="file_type",
                ),
                StringParser(
                    "AVRO",
                    CodeSegment,
                    type="file_type",
                ),
            ),
        ),
        Sequence("COMPRESSION", Ref("EqualsSegment"), Ref("CompressionType")),
        Sequence("TRIM_SPACE", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
        Sequence(
            "NULL_IF",
            Ref("EqualsSegment"),
            Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
        ),
    )


class OrcFileFormatTypeParameters(BaseSegment):
    """A Snowflake File Format Type Options segment for ORC.

    https://docs.snowflake.com/en/sql-reference/sql/create-file-format.html
    """

    type = "orc_file_format_type_parameters"

    match_grammar = OptionallyDelimited(
        Sequence(
            "TYPE",
            Ref("EqualsSegment"),
            OneOf(
                StringParser(
                    "'ORC'",
                    CodeSegment,
                    type="file_type",
                ),
                StringParser(
                    "ORC",
                    CodeSegment,
                    type="file_type",
                ),
            ),
        ),
        Sequence("TRIM_SPACE", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
        Sequence(
            "NULL_IF",
            Ref("EqualsSegment"),
            Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
        ),
    )


class ParquetFileFormatTypeParameters(BaseSegment):
    """A Snowflake File Format Type Options segment for PARQUET.

    https://docs.snowflake.com/en/sql-reference/sql/create-file-format.html
    """

    type = "parquet_file_format_type_parameters"

    match_grammar = OptionallyDelimited(
        Sequence(
            "TYPE",
            Ref("EqualsSegment"),
            OneOf(
                StringParser(
                    "'PARQUET'",
                    CodeSegment,
                    type="file_type",
                ),
                StringParser(
                    "PARQUET",
                    CodeSegment,
                    type="file_type",
                ),
            ),
        ),
        Sequence(
            "COMPRESSION",
            Ref("EqualsSegment"),
            Ref("CompressionType"),
        ),
        Sequence(
            OneOf(
                "SNAPPY_COMPRESSION",
                "BINARY_AS_TEXT",
                "USE_LOGICAL_TYPE",
                "TRIM_SPACE",
                "USE_VECTORIZED_SCANNER",
                "REPLACE_INVALID_CHARACTERS",
            ),
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
        ),
        Sequence(
            "NULL_IF",
            Ref("EqualsSegment"),
            Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
        ),
    )


class XmlFileFormatTypeParameters(BaseSegment):
    """A Snowflake File Format Type Options segment for XML.

    https://docs.snowflake.com/en/sql-reference/sql/create-file-format.html
    """

    type = "xml_file_format_type_parameters"

    match_grammar = OptionallyDelimited(
        Sequence(
            "TYPE",
            Ref("EqualsSegment"),
            OneOf(
                StringParser(
                    "'XML'",
                    CodeSegment,
                    type="file_type",
                ),
                StringParser(
                    "XML",
                    CodeSegment,
                    type="file_type",
                ),
            ),
        ),
        Sequence(
            "COMPRESSION",
            Ref("EqualsSegment"),
            Ref("CompressionType"),
        ),
        Sequence(
            OneOf(
                "IGNORE_UTF8_ERRORS",
                "PRESERVE_SPACE",
                "STRIP_OUTER_ELEMENT",
                "DISABLE_SNOWFLAKE_DATA",
                "DISABLE_AUTO_CONVERT",
                "SKIP_BYTE_ORDER_MARK",
            ),
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
        ),
    )


class DefinePipeSegment(BaseSegment):
    """A Snowflake DEFINE PIPE statement (specific to DCM projects).

    All pipe properties supported by CREATE PIPE are available in DEFINE PIPE:
    https://docs.snowflake.com/en/user-guide/dcm-projects/dcm-projects-supported-entities
    https://docs.snowflake.com/en/sql-reference/sql/create-pipe
    """

    type = "define_pipe_statement"

    match_grammar = Sequence(
        "DEFINE",
        "PIPE",
        Ref("ObjectReferenceSegment"),
        Indent,
        Ref("PipePropertiesGrammar", optional=True),
        Ref("CommentEqualsClauseSegment", optional=True),
        "AS",
        Ref("CopyIntoTableStatementSegment"),
        Dedent,
    )


class AlterPipeSegment(BaseSegment):
    """A snowflake `Alter PIPE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-pipe.html
    """

    type = "alter_pipe_segment"
    match_grammar = Sequence(
        "ALTER",
        "PIPE",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence(
                "SET",
                AnyNumberOf(
                    Sequence(
                        "PIPE_EXECUTION_PAUSED",
                        Ref("EqualsSegment"),
                        Ref("BooleanLiteralGrammar"),
                    ),
                    Sequence(
                        "ERROR_INTEGRATION",
                        Ref("EqualsSegment"),
                        Ref("ObjectReferenceSegment"),
                    ),
                    Ref("CommentEqualsClauseSegment"),
                ),
            ),
            Sequence(
                "UNSET",
                OneOf("PIPE_EXECUTION_PAUSED", "COMMENT"),
            ),
            Sequence(
                "SET",
                Ref("TagEqualsSegment"),
            ),
            Sequence(
                "UNSET",
                Sequence("TAG", Delimited(Ref("TagReferenceSegment"))),
            ),
            Sequence(
                "REFRESH",
                Sequence(
                    "PREFIX",
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegment"),
                    optional=True,
                ),
                Sequence(
                    "MODIFIED_AFTER",
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegment"),
                    optional=True,
                ),
            ),
        ),
        Ref("CommaSegment", optional=True),
    )


class FileFormatSegment(BaseSegment):
    """A Snowflake FILE_FORMAT Segment.

    https://docs.snowflake.com/en/sql-reference/sql/create-table.html
    https://docs.snowflake.com/en/sql-reference/sql/create-external-table.html
    https://docs.snowflake.com/en/sql-reference/sql/create-stage.html
    """

    type = "file_format_segment"
    match_grammar = OneOf(
        OneOf(
            Ref("QuotedLiteralSegment"),
            Ref("ObjectReferenceSegment"),
        ),
        Bracketed(
            Sequence(
                OneOf(
                    Sequence(
                        "FORMAT_NAME",
                        Ref("EqualsSegment"),
                        OneOf(
                            Ref("QuotedLiteralSegment"),
                            Ref("ObjectReferenceSegment"),
                        ),
                    ),
                    OneOf(
                        Ref("CsvFileFormatTypeParameters"),
                        Ref("JsonFileFormatTypeParameters"),
                        Ref("AvroFileFormatTypeParameters"),
                        Ref("OrcFileFormatTypeParameters"),
                        Ref("ParquetFileFormatTypeParameters"),
                        Ref("XmlFileFormatTypeParameters"),
                    ),
                ),
                Ref("FormatTypeOptions", optional=True),
            ),
        ),
    )


class FormatTypeOptions(BaseSegment):
    """A Snowflake formatTypeOptions.

    https://docs.snowflake.com/en/sql-reference/sql/copy-into-table.html#format-type-options
    https://docs.snowflake.com/en/sql-reference/sql/copy-into-location.html#format-type-options

    This part specifically works for the format:
        `FILE_FORMAT = (FORMAT_NAME = myformatname)`
    Another case:
        `FILE_FORMAT = (TYPE = mytype)` their fileFormatOptions are implemented in
    their specific `FormatTypeParameters`
    """

    type = "format_type_options"

    match_grammar = OneOf(
        # COPY INTO <location>, open for extension
        AnySetOf(
            Sequence(
                "COMPRESSION",
                Ref("EqualsSegment"),
                Ref("CompressionType"),
            ),
            Sequence(
                "RECORD_DELIMITER",
                Ref("EqualsSegment"),
                OneOf("NONE", Ref("QuotedLiteralSegment")),
            ),
            Sequence(
                "FIELD_DELIMITER",
                Ref("EqualsSegment"),
                OneOf("NONE", Ref("QuotedLiteralSegment")),
            ),
            Sequence(
                "ESCAPE",
                Ref("EqualsSegment"),
                OneOf("NONE", Ref("QuotedLiteralSegment")),
            ),
            Sequence(
                "ESCAPE_UNENCLOSED_FIELD",
                Ref("EqualsSegment"),
                OneOf("NONE", Ref("QuotedLiteralSegment")),
            ),
            Sequence(
                "DATA_FORMAT",
                Ref("EqualsSegment"),
                OneOf("AUTO", Ref("QuotedLiteralSegment")),
            ),
            Sequence(
                "TIME_FORMAT",
                Ref("EqualsSegment"),
                OneOf("NONE", Ref("QuotedLiteralSegment")),
            ),
            Sequence(
                "TIMESTAMP_FORMAT",
                Ref("EqualsSegment"),
                OneOf("NONE", Ref("QuotedLiteralSegment")),
            ),
            Sequence(
                "BINARY_FORMAT", Ref("EqualsSegment"), OneOf("HEX", "BASE64", "UTF8")
            ),
            Sequence(
                "FIELD_OPTIONALITY_ENCLOSED_BY",
                Ref("EqualsSegment"),
                OneOf("NONE", Ref("QuotedLiteralSegment")),
            ),
            Sequence(
                "NULL_IF",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
            Sequence(
                "EMPTY_FIELD_AS_NULL",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
            Sequence(
                "SNAPPY_COMPRESSION",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
        ),
        # COPY INTO <table>, open for extension
        AnySetOf(),
    )


class CreateExternalTableSegment(BaseSegment):
    """A snowflake `CREATE EXTERNAL TABLE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-external-table.html
    """

    type = "create_external_table_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "EXTERNAL",
        "TABLE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        OneOf(
            # Columns:
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("SingleIdentifierGrammar"),
                        Ref("DatatypeSegment"),
                        "AS",
                        OptionallyBracketed(
                            Sequence(
                                Ref("ExpressionSegment"),
                                Ref("InlineConstraintPropertiesSegment", optional=True),
                                Sequence(
                                    Ref.keyword("NOT", optional=True),
                                    "NULL",
                                    optional=True,
                                ),
                            )
                        ),
                    )
                ),
            ),
            Sequence("USING", "TEMPLATE", Ref("SelectableGrammar")),
            optional=True,
        ),
        # The use of AnySetOf is not strictly correct here, because LOCATION and
        # FILE_FORMAT are required parameters. They can however be in arbitrary order
        # with the other parameters.
        AnySetOf(
            Sequence("INTEGRATION", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
            Sequence(
                "PARTITION",
                "BY",
                Bracketed(Delimited(Ref("SingleIdentifierGrammar"))),
            ),
            Sequence(
                Sequence("WITH", optional=True),
                "LOCATION",
                Ref("EqualsSegment"),
                Ref("StagePath"),
            ),
            Sequence(
                "REFRESH_ON_CREATE",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
            Sequence(
                "AUTO_REFRESH",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
            Sequence(
                "PATTERN",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "FILE_FORMAT",
                Ref("EqualsSegment"),
                Ref("FileFormatSegment"),
            ),
            Sequence(
                "AWS_SNS_TOPIC",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "COPY",
                "GRANTS",
            ),
            Sequence(
                "PARTITION_TYPE",
                Ref("EqualsSegment"),
                "USER_SPECIFIED",
            ),
            Sequence(
                "TABLE_FORMAT",
                Ref("EqualsSegment"),
                "DELTA",
            ),
            Sequence(
                Ref.keyword("WITH", optional=True),
                "ROW",
                "ACCESS",
                "POLICY",
                Ref("ObjectReferenceSegment"),
                "ON",
                Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
            ),
            Ref("TagBracketedEqualsSegment"),
            Ref("CommentEqualsClauseSegment"),
            Ref("ContactBracketedGrammar"),
        ),
    )


class SemanticViewObjectReferenceSegment(BaseSegment):
    """The one-, two-, or three-part name of a semantic view."""

    type = "semantic_view_object_reference"
    match_grammar = Sequence(
        Ref("SingleIdentifierGrammar"),
        AnyNumberOf(
            Sequence(
                Ref("DotSegment"),
                Ref("SingleIdentifierGrammar"),
                allow_gaps=False,
            ),
            max_times=2,
        ),
        allow_gaps=False,
    )


class SemanticViewFieldReferenceSegment(BaseSegment):
    """An optionally logical-table-qualified semantic field or wildcard."""

    type = "semantic_view_field_reference"
    match_grammar = OneOf(
        Sequence(
            Ref("SingleIdentifierGrammar"),
            Ref("DotSegment"),
            OneOf(Ref("SingleIdentifierGrammar"), Ref("StarSegment")),
            allow_gaps=False,
        ),
        Ref("SingleIdentifierGrammar"),
    )


class SemanticViewExpressionSegment(BaseSegment):
    """An expression over fields in a semantic view."""

    type = "semantic_view_expression"
    match_grammar = OneOf(
        Ref("SemanticViewFieldReferenceSegment"),
        Ref("ExpressionSegment"),
    )


class SemanticViewMetricSegment(BaseSegment):
    """A metric expression with an optional output alias."""

    type = "semantic_view_metric"
    match_grammar = Sequence(
        Ref("SemanticViewExpressionSegment"),
        Ref(
            "AliasExpressionSegment",
            exclude=OneOf("METRICS", "FACTS", "DIMENSIONS", "WHERE"),
            optional=True,
        ),
    )


class SemanticViewFactSegment(BaseSegment):
    """A fact expression in a semantic-view query."""

    type = "semantic_view_fact"
    match_grammar = Ref("SemanticViewExpressionSegment")


class SemanticViewDimensionSegment(BaseSegment):
    """A dimension expression with an optional output alias."""

    type = "semantic_view_dimension"
    match_grammar = Sequence(
        Ref("SemanticViewExpressionSegment"),
        Ref(
            "AliasExpressionSegment",
            exclude=OneOf("METRICS", "FACTS", "DIMENSIONS", "WHERE"),
            optional=True,
        ),
    )


class SemanticViewMetricsClauseSegment(BaseSegment):
    """The METRICS clause of a semantic-view query."""

    type = "semantic_view_metrics_clause"
    match_grammar = Sequence(
        "METRICS",
        Delimited(Ref("SemanticViewMetricSegment")),
    )


class SemanticViewFactsClauseSegment(BaseSegment):
    """The FACTS clause of a semantic-view query."""

    type = "semantic_view_facts_clause"
    match_grammar = Sequence(
        "FACTS",
        Delimited(Ref("SemanticViewFactSegment")),
    )


class SemanticViewDimensionsClauseSegment(BaseSegment):
    """The DIMENSIONS clause of a semantic-view query."""

    type = "semantic_view_dimensions_clause"
    match_grammar = Sequence(
        "DIMENSIONS",
        Delimited(Ref("SemanticViewDimensionSegment")),
    )


class SemanticViewWhereClauseSegment(BaseSegment):
    """The pre-aggregation predicate of a semantic-view query."""

    type = "semantic_view_where_clause"
    match_grammar = Sequence(
        "WHERE",
        ImplicitIndent,
        Ref("ExpressionSegment"),
    )


class SemanticViewSegment(BaseSegment):
    """A Snowflake SEMANTIC_VIEW query in a FROM clause.

    https://docs.snowflake.com/en/sql-reference/constructs/semantic_view
    """

    type = "semantic_view"
    match_grammar = Sequence(
        "SEMANTIC_VIEW",
        Bracketed(
            Ref("SemanticViewObjectReferenceSegment"),
            OneOf(
                Ref("SemanticViewMetricsClauseSegment"),
                Ref("SemanticViewFactsClauseSegment"),
                Ref("SemanticViewDimensionsClauseSegment"),
                Sequence(
                    Ref("SemanticViewMetricsClauseSegment"),
                    Ref("SemanticViewDimensionsClauseSegment"),
                ),
                Sequence(
                    Ref("SemanticViewDimensionsClauseSegment"),
                    Ref("SemanticViewMetricsClauseSegment"),
                ),
                Sequence(
                    Ref("SemanticViewFactsClauseSegment"),
                    Ref("SemanticViewDimensionsClauseSegment"),
                ),
                Sequence(
                    Ref("SemanticViewDimensionsClauseSegment"),
                    Ref("SemanticViewFactsClauseSegment"),
                ),
            ),
            Ref("SemanticViewWhereClauseSegment", optional=True),
        ),
    )


class TableExpressionSegment(ansi.TableExpressionSegment):
    """The main table expression e.g. within a FROM clause."""

    match_grammar = OneOf(
        Ref("SemanticViewSegment"),
        Ref("BareFunctionSegment"),
        Ref(
            "FunctionSegment",
            exclude=Sequence("SEMANTIC_VIEW", Ref("StartBracketSegment")),
        ),
        Ref("TableReferenceSegment"),
        # Nested Selects
        Bracketed(Ref("SelectableGrammar")),
        Ref("ValuesClauseSegment"),
        Sequence(
            Ref("StagePath"),
            Bracketed(
                Delimited(
                    Sequence(
                        "FILE_FORMAT",
                        Ref("ParameterAssignerSegment"),
                        Ref("FileFormatSegment"),
                    ),
                    Sequence(
                        "PATTERN",
                        Ref("ParameterAssignerSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                ),
                optional=True,
            ),
        ),
    )


class PartitionBySegment(BaseSegment):
    """A `PARTITION BY` for `copy_into_location` functions."""

    type = "partition_by_segment"

    match_grammar: Matchable = Sequence(
        "PARTITION",
        "BY",
        Indent,
        # Brackets are optional in a partition by statement
        OptionallyBracketed(Delimited(Ref("ExpressionSegment"))),
        Dedent,
    )


class CopyIntoLocationStatementSegment(BaseSegment):
    """A Snowflake `COPY INTO <location>` statement.

    # https://docs.snowflake.com/en/sql-reference/sql/copy-into-location.html
    """

    type = "copy_into_location_statement"

    match_grammar = Sequence(
        "COPY",
        "INTO",
        Ref("StorageLocation"),
        Bracketed(Delimited(Ref("ColumnReferenceSegment")), optional=True),
        Sequence(
            "FROM",
            OneOf(
                Ref("TableReferenceSegment"),
                Bracketed(Ref("SelectableGrammar")),
            ),
            optional=True,
        ),
        OneOf(
            Ref("S3ExternalStageParameters"),
            Ref("AzureBlobStorageExternalStageParameters"),
            optional=True,
        ),
        Ref("InternalStageParameters", optional=True),
        AnySetOf(
            Ref("PartitionBySegment"),
            Sequence(
                "FILE_FORMAT",
                Ref("EqualsSegment"),
                Ref("FileFormatSegment"),
            ),
            # We explode the CopyOptionsSegments because the AnySetOf may appear in any
            # order for these other elements as well.
            *CopyOptionsSegment._copy_options_matchables,
            Sequence(
                "VALIDATION_MODE",
                Ref("EqualsSegment"),
                Ref("ValidationModeOptionSegment"),
            ),
            Sequence(
                "HEADER",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
        ),
    )


class CopyIntoTableStatementSegment(BaseSegment):
    """A Snowflake `COPY INTO <table>` statement.

    # https://docs.snowflake.com/en/sql-reference/sql/copy-into-table.html
    """

    type = "copy_into_table_statement"

    match_grammar = Sequence(
        "COPY",
        "INTO",
        Ref("TableReferenceSegment"),
        Bracketed(Delimited(Ref("ColumnReferenceSegment")), optional=True),
        Sequence(
            "FROM",
            OneOf(
                Ref("StorageLocation"),
                Bracketed(Ref("SelectStatementSegment")),
                Ref("FunctionSegment"),
            ),
            optional=True,
        ),
        OneOf(
            Ref("S3ExternalStageParameters"),
            Ref("AzureBlobStorageExternalStageParameters"),
            optional=True,
        ),
        Ref("InternalStageParameters", optional=True),
        AnySetOf(
            Sequence(
                "FILES",
                Ref("EqualsSegment"),
                Bracketed(
                    Delimited(
                        Ref("QuotedLiteralSegment"),
                    ),
                ),
            ),
            Sequence(
                "PATTERN",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("ReferencedVariableNameSegment"),
                ),
            ),
            Sequence(
                "FILE_FORMAT",
                Ref("EqualsSegment"),
                Ref("FileFormatSegment"),
            ),
            # We explode the CopyOptionsSegments because the AnySetOf may appear in any
            # order for these other elements as well.
            *CopyOptionsSegment._copy_options_matchables,
            # Only valid when loading into a table.
            Sequence(
                "LOAD_MODE",
                Ref("EqualsSegment"),
                OneOf("FULL_INGEST", "ADD_FILES_COPY"),
            ),
        ),
        Sequence(
            "VALIDATION_MODE",
            Ref("EqualsSegment"),
            Ref("ValidationModeOptionSegment"),
            optional=True,
        ),
    )


class CopyFilesIntoLocationStatementSegment(BaseSegment):
    """A Snowflake `COPY FILE INTO <location> FROM <location>` statement.

    # https://docs.snowflake.com/en/sql-reference/sql/copy-files.html
    """

    type = "copy_files_into_location_statement"

    match_grammar = Sequence(
        "COPY",
        "FILES",
        "INTO",
        Ref("StorageLocation"),
        "FROM",
        Ref("StorageLocation"),
        AnySetOf(
            Sequence(
                "FILES",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
            Sequence(
                "PATTERN",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "DETAILED_OUTPUT",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
            optional=True,
        ),
    )


class StorageLocation(BaseSegment):
    """A Snowflake storage location.

    https://docs.snowflake.com/en/sql-reference/sql/copy-into-table.html#syntax
    """

    type = "storage_location"

    match_grammar = OneOf(
        Ref("StagePath"),
        Ref("S3Path"),
        Ref("GCSPath"),
        Ref("AzureBlobStoragePath"),
    )


class InternalStageParameters(BaseSegment):
    """Parameters for an internal stage in Snowflake.

    https://docs.snowflake.com/en/sql-reference/sql/create-stage.html
    https://docs.snowflake.com/en/sql-reference/sql/alter-stage.html
    """

    name = "internal_stage_parameters"
    type = "stage_parameters"

    match_grammar = Sequence(
        Sequence(
            "ENCRYPTION",
            Ref("EqualsSegment"),
            Bracketed(
                "TYPE",
                Ref("EqualsSegment"),
                Ref("SnowflakeEncryptionOption"),
            ),
            optional=True,
        ),
    )


class S3ExternalStageParameters(BaseSegment):
    """Parameters for an S3 external stage in Snowflake.

    https://docs.snowflake.com/en/sql-reference/sql/create-stage.html
    https://docs.snowflake.com/en/sql-reference/sql/alter-stage.html
    """

    name = "s3_external_stage_parameters"
    type = "stage_parameters"

    match_grammar = Sequence(
        OneOf(
            Sequence(
                "STORAGE_INTEGRATION",
                Ref("EqualsSegment"),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "CREDENTIALS",
                Ref("EqualsSegment"),
                Bracketed(
                    OneOf(
                        Sequence(
                            "AWS_KEY_ID",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                            "AWS_SECRET_KEY",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                            Sequence(
                                "AWS_TOKEN",
                                Ref("EqualsSegment"),
                                Ref("QuotedLiteralSegment"),
                                optional=True,
                            ),
                        ),
                        Sequence(
                            "AWS_ROLE",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                    )
                ),
            ),
            optional=True,
        ),
        Sequence(
            "ENCRYPTION",
            Ref("EqualsSegment"),
            Bracketed(
                OneOf(
                    Sequence(
                        Sequence(
                            "TYPE",
                            Ref("EqualsSegment"),
                            Ref("S3EncryptionOption"),
                            optional=True,
                        ),
                        "MASTER_KEY",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence("TYPE", Ref("EqualsSegment"), Ref("S3EncryptionOption")),
                    Sequence(
                        "TYPE",
                        Ref("EqualsSegment"),
                        Ref("S3EncryptionOption"),
                        Sequence(
                            "KMS_KEY_ID",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                            optional=True,
                        ),
                    ),
                    Sequence("TYPE", Ref("EqualsSegment"), "NONE"),
                )
            ),
            optional=True,
        ),
    )


class GCSExternalStageParameters(BaseSegment):
    """Parameters for a GCS external stage in Snowflake.

    https://docs.snowflake.com/en/sql-reference/sql/create-stage.html
    https://docs.snowflake.com/en/sql-reference/sql/alter-stage.html
    """

    name = "gcs_external_stage_parameters"
    type = "stage_parameters"

    match_grammar = Sequence(
        Sequence(
            "STORAGE_INTEGRATION",
            Ref("EqualsSegment"),
            Ref("ObjectReferenceSegment"),
            optional=True,
        ),
        Sequence(
            "ENCRYPTION",
            Ref("EqualsSegment"),
            Bracketed(
                Sequence(
                    "TYPE",
                    Ref("EqualsSegment"),
                    OneOf(
                        Sequence(
                            Ref("GCSEncryptionOption"),
                            Sequence(
                                "KMS_KEY_ID",
                                Ref("EqualsSegment"),
                                Ref("QuotedLiteralSegment"),
                                optional=True,
                            ),
                        ),
                        "NONE",
                    ),
                )
            ),
            optional=True,
        ),
    )


class AzureBlobStorageExternalStageParameters(BaseSegment):
    """Parameters for an Azure Blob Storage external stage in Snowflake.

    https://docs.snowflake.com/en/sql-reference/sql/create-stage.html
    https://docs.snowflake.com/en/sql-reference/sql/alter-stage.html
    """

    name = "azure_blob_storage_external_stage_parameters"
    type = "stage_parameters"

    match_grammar = Sequence(
        OneOf(
            Sequence(
                "STORAGE_INTEGRATION",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"), Ref("ReferencedVariableNameSegment")
                ),
            ),
            Sequence(
                "CREDENTIALS",
                Ref("EqualsSegment"),
                Bracketed(
                    Sequence("AZURE_SAS_TOKEN"),
                    Ref("EqualsSegment"),
                    OneOf(
                        Ref("QuotedLiteralSegment"),
                        Ref("ReferencedVariableNameSegment"),
                    ),
                ),
            ),
            optional=True,
        ),
        Sequence(
            "ENCRYPTION",
            Ref("EqualsSegment"),
            Bracketed(
                Sequence(
                    "TYPE",
                    Ref("EqualsSegment"),
                    OneOf(
                        Sequence(
                            Ref("AzureBlobStorageEncryptionOption"),
                            Sequence(
                                "MASTER_KEY",
                                Ref("EqualsSegment"),
                                Ref("QuotedLiteralSegment"),
                                optional=True,
                            ),
                        ),
                        "NONE",
                    ),
                )
            ),
            optional=True,
        ),
    )


class CreateStageSegment(BaseSegment):
    """A Snowflake CREATE STAGE statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-stage.html
    """

    type = "create_stage_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("AlterOrReplaceGrammar", optional=True),
        Ref.keyword("TEMPORARY", optional=True),
        "STAGE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Indent,
        OneOf(
            # Internal stages
            Sequence(
                Ref("InternalStageParameters", optional=True),
                Sequence(
                    "DIRECTORY",
                    Ref("EqualsSegment"),
                    Bracketed(
                        Sequence(
                            "ENABLE",
                            Ref("EqualsSegment"),
                            Ref("BooleanLiteralGrammar"),
                        )
                    ),
                    optional=True,
                ),
            ),
            OneOf(
                Sequence(
                    "URL",
                    Ref("EqualsSegment"),
                    OneOf(
                        Ref("S3Path"),
                        Ref("GCSPath"),
                        Ref("AzureBlobStoragePath"),
                        Ref("ReferencedVariableNameSegment"),
                    ),
                    OneOf(
                        # External S3 stage
                        Ref("S3ExternalStageOptionsGrammar"),
                        # External GCS stage
                        Ref("GCSExternalStageOptionsGrammar"),
                        # External Azure Blob Storage stage
                        Ref("AzureBlobStorageExternalStageOptionsGrammar"),
                        optional=True,
                    ),
                ),
                Sequence(
                    OneOf(
                        # External S3 stage
                        Ref("S3ExternalStageOptionsGrammar"),
                        # External GCS stage
                        Ref("GCSExternalStageOptionsGrammar"),
                        # External Azure Blob Storage stage
                        Ref("AzureBlobStorageExternalStageOptionsGrammar"),
                        optional=True,
                    ),
                    "URL",
                    Ref("EqualsSegment"),
                    OneOf(
                        Ref("S3Path"),
                        Ref("GCSPath"),
                        Ref("AzureBlobStoragePath"),
                        Ref("ReferencedVariableNameSegment"),
                    ),
                ),
            ),
            optional=True,
        ),
        Sequence(
            "FILE_FORMAT", Ref("EqualsSegment"), Ref("FileFormatSegment"), optional=True
        ),
        Sequence(
            "COPY_OPTIONS",
            Ref("EqualsSegment"),
            Bracketed(Ref("CopyOptionsSegment")),
            optional=True,
        ),
        Ref("TagBracketedEqualsSegment", optional=True),
        Ref("CommentEqualsClauseSegment", optional=True),
        Dedent,
    )


class DefineStageSegment(BaseSegment):
    """A Snowflake DEFINE STAGE statement (specific to DCM projects).

    DCM projects support both internal and external stages:
    https://docs.snowflake.com/en/user-guide/dcm-projects/dcm-projects-supported-entities
    """

    type = "define_stage_statement"

    match_grammar = Sequence(
        "DEFINE",
        "STAGE",
        Ref("ObjectReferenceSegment"),
        Indent,
        OneOf(
            # Internal stages
            Sequence(
                Ref("InternalStageParameters", optional=True),
                Sequence(
                    "DIRECTORY",
                    Ref("EqualsSegment"),
                    Bracketed(
                        Sequence(
                            "ENABLE",
                            Ref("EqualsSegment"),
                            Ref("BooleanLiteralGrammar"),
                        )
                    ),
                    optional=True,
                ),
                optional=True,
            ),
            # External stages, with each cloud's parameters bound to its
            # URL scheme (mirroring CreateStageSegment)
            Sequence(
                "URL",
                Ref("EqualsSegment"),
                OneOf(
                    # External S3 stage
                    Sequence(
                        Ref("S3Path"),
                        Ref("S3ExternalStageOptionsGrammar", optional=True),
                    ),
                    # External GCS stage
                    Sequence(
                        Ref("GCSPath"),
                        Ref("GCSExternalStageOptionsGrammar", optional=True),
                    ),
                    # External Azure Blob Storage stage
                    Sequence(
                        Ref("AzureBlobStoragePath"),
                        Ref(
                            "AzureBlobStorageExternalStageOptionsGrammar", optional=True
                        ),
                    ),
                    # Variable URLs: the cloud is unknown, so accept any
                    # cloud's parameter set
                    Sequence(
                        Ref("ReferencedVariableNameSegment"),
                        OneOf(
                            Ref("S3ExternalStageOptionsGrammar"),
                            Ref("GCSExternalStageOptionsGrammar"),
                            Ref("AzureBlobStorageExternalStageOptionsGrammar"),
                            optional=True,
                        ),
                    ),
                ),
            ),
            optional=True,
        ),
        Sequence(
            "FILE_FORMAT", Ref("EqualsSegment"), Ref("FileFormatSegment"), optional=True
        ),
        Ref("TagBracketedEqualsSegment", optional=True),
        Ref("CommentEqualsClauseSegment", optional=True),
        Dedent,
    )


class AlterStageSegment(BaseSegment):
    """A Snowflake ALTER STAGE statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-stage.html
    """

    type = "alter_stage_statement"

    match_grammar = Sequence(
        "ALTER",
        "STAGE",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence(
                "SET",
                Indent,
                OneOf(
                    Sequence(
                        OneOf(
                            Ref("InternalStageParameters"),
                            Sequence(
                                Sequence(
                                    "URL",
                                    Ref("EqualsSegment"),
                                    Ref("S3Path"),
                                    optional=True,
                                ),
                                Ref(
                                    "S3ExternalStageParameters",
                                    optional=True,
                                ),
                            ),
                            Sequence(
                                Sequence(
                                    "URL",
                                    Ref("EqualsSegment"),
                                    Ref("GCSPath"),
                                    optional=True,
                                ),
                                Ref(
                                    "GCSExternalStageParameters",
                                    optional=True,
                                ),
                            ),
                            Sequence(
                                Sequence(
                                    "URL",
                                    Ref("EqualsSegment"),
                                    Ref("AzureBlobStoragePath"),
                                    optional=True,
                                ),
                                Ref(
                                    "AzureBlobStorageExternalStageParameters",
                                    optional=True,
                                ),
                            ),
                            optional=True,
                        ),
                        Sequence(
                            "FILE_FORMAT",
                            Ref("EqualsSegment"),
                            Ref("FileFormatSegment"),
                            optional=True,
                        ),
                        Sequence(
                            "COPY_OPTIONS",
                            Ref("EqualsSegment"),
                            Bracketed(Ref("CopyOptionsSegment")),
                            optional=True,
                        ),
                        Ref("CommentEqualsClauseSegment", optional=True),
                    ),
                    Ref("TagEqualsSegment"),
                ),
                Dedent,
            ),
            Sequence(
                "REFRESH",
                Sequence(
                    "SUBPATH",
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegment"),
                    optional=True,
                ),
            ),
        ),
    )


class CreateStreamStatementSegment(BaseSegment):
    """A Snowflake `CREATE STREAM` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-stream.html
    """

    type = "create_stream_statement"

    match_grammar = Sequence(
        OneOf(
            Sequence(
                "CREATE",
                Ref("AlterOrReplaceGrammar", optional=True),
                "STREAM",
                Ref("IfNotExistsGrammar", optional=True),
            ),
            Sequence("DEFINE", "STREAM"),
        ),
        Ref("ObjectReferenceSegment"),
        Ref("TagBracketedEqualsSegment", optional=True),
        Sequence("COPY", "GRANTS", optional=True),
        "ON",
        OneOf(
            Sequence(
                OneOf(
                    "TABLE",
                    "VIEW",
                    Sequence("DYNAMIC", "TABLE"),
                    Sequence("EVENT", "TABLE"),
                ),
                Ref("ObjectReferenceSegment"),
                OneOf(
                    Ref("FromAtExpressionSegment"),
                    Ref("FromBeforeExpressionSegment"),
                    optional=True,
                ),
                AnySetOf(
                    Sequence(
                        "APPEND_ONLY",
                        Ref("EqualsSegment"),
                        Ref("BooleanLiteralGrammar"),
                    ),
                    Sequence(
                        "SHOW_INITIAL_ROWS",
                        Ref("EqualsSegment"),
                        Ref("BooleanLiteralGrammar"),
                    ),
                ),
            ),
            Sequence(
                "EXTERNAL",
                "TABLE",
                Ref("ObjectReferenceSegment"),
                OneOf(
                    Ref("FromAtExpressionSegment"),
                    Ref("FromBeforeExpressionSegment"),
                    optional=True,
                ),
                Sequence(
                    "INSERT_ONLY",
                    Ref("EqualsSegment"),
                    Ref("TrueSegment"),
                    optional=True,
                ),
            ),
            Sequence(
                "STAGE",
                Ref("ObjectReferenceSegment"),
            ),
        ),
        Ref("CommentEqualsClauseSegment", optional=True),
    )


class CreateNotebookStatementSegment(BaseSegment):
    """A Snowflake `CREATE NOTEBOOK` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-notebook
    """

    type = "create_notebook_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "NOTEBOOK",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        AnySetOf(
            Sequence("FROM", Ref("QuotedLiteralSegment")),
            Sequence("MAIN_FILE", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
            Ref("CommentEqualsClauseSegment"),
            Sequence(
                "QUERY_WAREHOUSE",
                Ref("EqualsSegment"),
                OneOf(Ref("ObjectReferenceSegment"), Ref("QuotedLiteralSegment")),
            ),
            Sequence(
                "IDLE_AUTO_SHUTDOWN_TIME_SECONDS",
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
            ),
            Sequence("RUNTIME_NAME", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
            Sequence("COMPUTE_POOL", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
            Sequence(
                "WAREHOUSE",
                Ref("EqualsSegment"),
                OneOf(Ref("ObjectReferenceSegment"), Ref("QuotedLiteralSegment")),
            ),
            optional=True,
        ),
    )


class CreateStreamlitStatementSegment(BaseSegment):
    """A Snowflake `CREATE STREAMLIT` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-streamlit.html
    """

    type = "create_streamlit_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "STREAMLIT",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        AnySetOf(
            # Current syntax: copy the app source from a stage location.
            Sequence("FROM", Ref("StagePath")),
            # Legacy syntax: point at a directory in a named internal stage.
            Sequence(
                "ROOT_LOCATION",
                Ref("EqualsSegment"),
                Ref("StagePath"),
            ),
            Sequence(
                "MAIN_FILE",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "QUERY_WAREHOUSE",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "RUNTIME_NAME",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "COMPUTE_POOL",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Ref("CommentEqualsClauseSegment"),
            Sequence(
                "TITLE",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "IMPORTS",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
            Ref("ExternalAccessIntegrationsEqualsSegment"),
            Ref("SecretsEqualsSegment"),
            optional=True,
        ),
    )


class CreateCortexSearchServiceStatementSegment(BaseSegment):
    """A Snowflake `CREATE CORTEX SEARCH SERVICE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-cortex-search
    """

    type = "create_cortex_search_service_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Sequence("CORTEX", "SEARCH", "SERVICE"),
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Sequence(
            "ON",
            Ref("ColumnReferenceSegment"),
        ),
        Sequence(
            Ref("PrimaryKeyGrammar"),
            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
            optional=True,
        ),
        Sequence(
            "ATTRIBUTES",
            Delimited(Ref("ColumnReferenceSegment")),
            optional=True,
        ),
        Sequence(
            "WAREHOUSE",
            Ref("EqualsSegment"),
            OneOf(
                Ref("ObjectReferenceSegment"),
                Ref("QuotedLiteralSegment"),
            ),
        ),
        Sequence(
            "TARGET_LAG",
            Ref("EqualsSegment"),
            Ref("DynamicTableTargetLagSegment"),
        ),
        Sequence(
            "EMBEDDING_MODEL",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Ref("CommentEqualsClauseSegment", optional=True),
        Sequence(
            "AS",
            OptionallyBracketed(Ref("SelectableGrammar")),
        ),
    )


class AlterStreamStatementSegment(BaseSegment):
    """A Snowflake `ALTER STREAM` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-stream.html
    """

    type = "alter_stream_statement"

    match_grammar = Sequence(
        "ALTER",
        "STREAM",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence(
                "SET",
                Sequence(
                    "APPEND_ONLY",
                    Ref("EqualsSegment"),
                    Ref("BooleanLiteralGrammar"),
                    optional=True,
                ),
                Sequence(
                    "INSERT_ONLY",
                    Ref("EqualsSegment"),
                    Ref("TrueSegment"),
                    optional=True,
                ),
                Ref("TagEqualsSegment", optional=True),
                Ref("CommentEqualsClauseSegment", optional=True),
            ),
            Sequence(
                "UNSET",
                OneOf(
                    Sequence("TAG", Delimited(Ref("TagReferenceSegment"))),
                    "COMMENT",
                ),
            ),
        ),
    )


class AlterStreamlitStatementSegment(BaseSegment):
    """A Snowflake `ALTER STREAMLIT` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-streamlit.html
    """

    type = "alter_streamlit_statement"

    match_grammar = Sequence(
        "ALTER",
        "STREAMLIT",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence(
                "SET",
                AnySetOf(
                    Sequence(
                        "ROOT_LOCATION",
                        Ref("EqualsSegment"),
                        Ref("StagePath"),
                    ),
                    Sequence(
                        "MAIN_FILE",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "QUERY_WAREHOUSE",
                        Ref("EqualsSegment"),
                        OneOf(
                            Ref("ObjectReferenceSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                    ),
                    Sequence(
                        "RUNTIME_NAME",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "COMPUTE_POOL",
                        Ref("EqualsSegment"),
                        OneOf(
                            Ref("ObjectReferenceSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                    ),
                    Ref("CommentEqualsClauseSegment"),
                    Sequence(
                        "TITLE",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "IMPORTS",
                        Ref("EqualsSegment"),
                        Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
                    ),
                    Ref("ExternalAccessIntegrationsEqualsSegment"),
                    Ref("SecretsEqualsSegment"),
                    optional=True,
                ),
            ),
            Sequence(
                "UNSET",
                Delimited(
                    OneOf(
                        "SECRETS",
                        "EXTERNAL_ACCESS_INTEGRATIONS",
                        "QUERY_WAREHOUSE",
                        "TITLE",
                        "COMMENT",
                    ),
                ),
            ),
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
        ),
    )


class AlterNotebookStatementSegment(BaseSegment):
    """A Snowflake `ALTER NOTEBOOK` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-notebook
    """

    type = "alter_notebook_statement"

    match_grammar = Sequence(
        "ALTER",
        "NOTEBOOK",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence(
                "SET",
                AnySetOf(
                    Ref("CommentEqualsClauseSegment"),
                    Sequence(
                        "QUERY_WAREHOUSE",
                        Ref("EqualsSegment"),
                        OneOf(
                            Ref("ObjectReferenceSegment"), Ref("QuotedLiteralSegment")
                        ),
                    ),
                    Sequence(
                        "IDLE_AUTO_SHUTDOWN_TIME_SECONDS",
                        Ref("EqualsSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                    Ref("SecretsEqualsSegment"),
                    min_times=1,
                ),
            ),
            Sequence(
                "UNSET",
                Delimited(OneOf("QUERY_WAREHOUSE", "COMMENT")),
            ),
        ),
    )


class AlterCortexSearchServiceStatementSegment(BaseSegment):
    """A Snowflake `ALTER CORTEX SEARCH SERVICE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-cortex-search
    """

    type = "alter_cortex_search_service_statement"

    match_grammar = Sequence(
        "ALTER",
        Sequence("CORTEX", "SEARCH", "SERVICE"),
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence(
                OneOf("SUSPEND", "RESUME"),
                OneOf("INDEXING", "SERVING", optional=True),
            ),
            "REFRESH",
            Sequence(
                "SET",
                AnySetOf(
                    Sequence(
                        "WAREHOUSE",
                        Ref("EqualsSegment"),
                        OneOf(
                            Ref("ObjectReferenceSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        optional=True,
                    ),
                    Sequence(
                        "TARGET_LAG",
                        Ref("EqualsSegment"),
                        Ref("DynamicTableTargetLagSegment"),
                        optional=True,
                    ),
                    Sequence(
                        Ref("PrimaryKeyGrammar"),
                        Ref("EqualsSegment"),
                        Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                        optional=True,
                    ),
                    Ref("CommentEqualsClauseSegment", optional=True),
                ),
            ),
            Sequence("UNSET", Ref("PrimaryKeyGrammar")),
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence(
                "ADD",
                "SCORING",
                "PROFILE",
                Ref("IfNotExistsGrammar", optional=True),
                Ref("SingleIdentifierGrammar"),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "DROP",
                "SCORING",
                "PROFILE",
                Ref("IfExistsGrammar", optional=True),
                Ref("SingleIdentifierGrammar"),
            ),
        ),
    )


class ShowStatementSegment(BaseSegment):
    """A snowflake `SHOW` statement.

    https://docs.snowflake.com/en/sql-reference/sql/show.html
    """

    _object_types_plural = OneOf(
        "ALERTS",
        "PARAMETERS",
        Sequence("GLOBAL", "ACCOUNTS"),
        "REGIONS",
        Sequence("REPLICATION", "ACCOUNTS"),
        Sequence("REPLICATION", "DATABASES"),
        "PARAMETERS",
        "VARIABLES",
        "TRANSACTIONS",
        "LOCKS",
        "PARAMETERS",
        "FUNCTIONS",
        Sequence("NETWORK", "POLICIES"),
        "SHARES",
        "ROLES",
        "GRANTS",
        "USERS",
        "WAREHOUSES",
        "DATABASES",
        Sequence(
            OneOf(
                "API",
                "CATALOG",
                Sequence("EXTERNAL", "ACCESS"),
                "NOTIFICATION",
                "SECURITY",
                "STORAGE",
                optional=True,
            ),
            "INTEGRATIONS",
        ),
        "SCHEMAS",
        "OBJECTS",
        Sequence(
            OneOf("DYNAMIC", "EXTERNAL", "ICEBERG", "HYBRID", "EVENT", optional=True),
            "TABLES",
        ),
        "VIEWS",
        Sequence("MATERIALIZED", "VIEWS"),
        Sequence("MASKING", "POLICIES"),
        Sequence("AGGREGATION", "POLICIES"),
        Sequence("PROJECTION", "POLICIES"),
        "COLUMNS",
        Sequence("FILE", "FORMATS"),
        "SEQUENCES",
        "SECRETS",
        "STAGES",
        "PIPES",
        "STREAMS",
        "STREAMLITS",
        "MODELS",
        "NOTEBOOKS",
        "CONNECTIONS",
        Sequence("MANAGED", "ACCOUNTS"),
        Sequence("PRIMARY", "KEYS"),
        "TASKS",
        "WORKSPACES",
        "DEPLOYMENTS",
        Sequence("DBT", "PROJECTS"),
        Sequence("MCP", "SERVERS"),
        Sequence("DCM", "PROJECTS"),
        Sequence("USER", "FUNCTIONS"),
        Sequence("EXTERNAL", "FUNCTIONS"),
        "PROCEDURES",
        Sequence("FUTURE", "GRANTS"),
        Sequence("EXTERNAL", "VOLUMES"),
        Sequence("PASSWORD", "POLICIES"),
        Sequence("CORTEX", "SEARCH", "SERVICES"),
        Sequence("GIT", OneOf("BRANCHES", "TAGS", "REPOSITORIES")),
        Sequence("IMAGE", "REPOSITORIES"),
        "IMAGES",
        Sequence("RESOURCE", "MONITORS"),
        Sequence("COMPUTE", "POOLS"),
        Sequence("STORAGE", "LIFECYCLE", "POLICIES"),
        "TAGS",
        Sequence("ROW", "ACCESS", "POLICIES"),
        Sequence(
            OneOf("AUTHENTICATION", "JOIN", "PACKAGES", "PRIVACY", "SESSION"),
            "POLICIES",
        ),
        Sequence("DATA", "METRIC", "FUNCTIONS"),
        Sequence("NETWORK", "RULES"),
    )

    _object_scope_types = OneOf(
        "ACCOUNT",
        "SESSION",
        # Unlike the scopes below, APPLICATION and APPLICATION PACKAGE always
        # require the object name.
        Sequence(
            "APPLICATION",
            Ref.keyword("PACKAGE", optional=True),
            Ref("ObjectReferenceSegment"),
        ),
        Sequence(
            OneOf(
                "DATABASE",
                "SCHEMA",
                "SHARE",
                "ROLE",
                "TABLE",
                "TASK",
                "USER",
                "WAREHOUSE",
                "VIEW",
                "WORKSPACE",
                Sequence("DBT", "PROJECT"),
                Sequence("DCM", "PROJECT"),
                Sequence("GIT", "REPOSITORY"),
                Sequence("IMAGE", "REPOSITORY"),
            ),
            # The name is optional, so don't read `ROOT ONLY` as the name.
            Ref(
                "ObjectReferenceSegment",
                exclude=Sequence("ROOT", "ONLY"),
                optional=True,
            ),
        ),
    )

    type = "show_statement"

    match_grammar = Sequence(
        "SHOW",
        OneOf("TERSE", optional=True),
        _object_types_plural,
        OneOf("HISTORY", optional=True),
        Sequence("LIKE", Ref("QuotedLiteralSegment"), optional=True),
        # Some SHOW commands (e.g. ROW ACCESS / MASKING POLICIES) document LIMIT
        # before the IN clause, others after it, so both positions are accepted.
        Sequence(
            Ref("LimitClauseSegment"),
            Sequence("FROM", Ref("QuotedLiteralSegment"), optional=True),
            optional=True,
        ),
        Sequence(
            OneOf("ON", "TO", "OF", "IN"),
            OneOf(
                Sequence(_object_scope_types),
                Ref("ObjectReferenceSegment"),
            ),
            optional=True,
        ),
        Sequence("STARTS", "WITH", Ref("QuotedLiteralSegment"), optional=True),
        # Only documented for SHOW TASKS.
        # https://docs.snowflake.com/en/sql-reference/sql/show-tasks
        Sequence("ROOT", "ONLY", optional=True),
        Sequence("WITH", "PRIMARY", Ref("ObjectReferenceSegment"), optional=True),
        Sequence(
            Ref("LimitClauseSegment"),
            Sequence("FROM", Ref("QuotedLiteralSegment"), optional=True),
            optional=True,
        ),
    )


class AlterAccountStatementSegment(BaseSegment):
    """`ALTER ACCOUNT` statement.

    ALTER ACCOUNT SET { [ accountParams ] [ objectParams ] [ sessionParams ] }

    ALTER ACCOUNT UNSET <param_name> [ , ... ]

    ALTER ACCOUNT SET RESOURCE_MONITOR = <monitor_name>

    ALTER ACCOUNT SET { PASSWORD | SESSION } POLICY <policy_name>

    ALTER ACCOUNT UNSET { PASSWORD | SESSION } POLICY

    ALTER ACCOUNT SET TAG <tag_name> = '<tag_value>' [, <tag_name> = '<tag_value>' ...]

    ALTER ACCOUNT UNSET TAG <tag_name> [ , <tag_name> ... ]

    https://docs.snowflake.com/en/sql-reference/sql/alter-account

    All the account parameters can be found here
    https://docs.snowflake.com/en/sql-reference/parameters
    """

    type = "alter_account_statement"

    match_grammar = Sequence(
        "ALTER",
        "ACCOUNT",
        OneOf(
            Sequence(
                "SET",
                "RESOURCE_MONITOR",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("NakedIdentifierSegment"),
                    Ref("QuotedIdentifierSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "SET",
                OneOf("PASSWORD", "SESSION"),
                "POLICY",
                Ref("TableReferenceSegment"),
            ),
            Sequence(
                "SET",
                Ref("TagEqualsSegment"),
            ),
            Sequence(
                "SET",
                Delimited(
                    Sequence(
                        Ref("ParameterNameSegment"),
                        Ref("EqualsSegment"),
                        OneOf(
                            Ref("BooleanLiteralGrammar"),
                            Ref("QuotedLiteralSegment"),
                            Ref("NumericLiteralSegment"),
                            Ref("NakedIdentifierSegment"),
                            Ref("TableReferenceSegment"),
                        ),
                    ),
                ),
            ),
            Sequence(
                "UNSET",
                OneOf("PASSWORD", "SESSION"),
                "POLICY",
            ),
            Sequence(
                "UNSET",
                OneOf(
                    Sequence("TAG", Delimited(Ref("TagReferenceSegment"))),
                    Delimited(Ref("NakedIdentifierSegment")),
                ),
            ),
        ),
    )


class AlterUserStatementSegment(BaseSegment):
    """`ALTER USER` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-user.html

    All user parameters can be found here
    https://docs.snowflake.com/en/sql-reference/parameters.html
    """

    type = "alter_user_statement"

    match_grammar = Sequence(
        "ALTER",
        "USER",
        Ref("IfExistsGrammar", optional=True),
        Ref("RoleReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence("RESET", "PASSWORD"),
            Sequence("ABORT", "ALL", "QUERIES"),
            Sequence(
                "ADD",
                "DELEGATED",
                "AUTHORIZATION",
                "OF",
                "ROLE",
                Ref("ObjectReferenceSegment"),
                "TO",
                "SECURITY",
                "INTEGRATION",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "REMOVE",
                "DELEGATED",
                OneOf(
                    Sequence(
                        "AUTHORIZATION", "OF", "ROLE", Ref("ObjectReferenceSegment")
                    ),
                    "AUTHORIZATIONS",
                ),
                "FROM",
                "SECURITY",
                "INTEGRATION",
                Ref("ObjectReferenceSegment"),
            ),
            # ALTER USER ... SET { AUTHENTICATION | PASSWORD | SESSION } POLICY
            # https://docs.snowflake.com/en/sql-reference/sql/alter-user
            Sequence(
                "SET",
                OneOf("AUTHENTICATION", "PASSWORD", "SESSION"),
                "POLICY",
                Ref("ObjectReferenceSegment"),
                Ref.keyword("FORCE", optional=True),
            ),
            Sequence(
                "UNSET",
                OneOf("AUTHENTICATION", "PASSWORD", "SESSION"),
                "POLICY",
            ),
            Sequence("SET", Ref("WorkloadIdentityPropertyGrammar")),
            Sequence("SET", Ref("TagEqualsSegment")),
            Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
            # Snowflake supports the SET command with space delimited parameters, but
            # it also supports using commas which is better supported by `Delimited`, so
            # we will just use that.
            Sequence(
                "SET",
                OptionallyDelimited(
                    OneOf(
                        # DEFAULT_SECONDARY_ROLES takes a bracketed list rather
                        # than a plain literal, e.g. `('ALL')` or `()` (an
                        # empty list disables secondary roles for the user).
                        Sequence(
                            "DEFAULT_SECONDARY_ROLES",
                            Ref("EqualsSegment"),
                            Bracketed(Ref("QuotedLiteralSegment", optional=True)),
                        ),
                        Sequence(
                            Ref("ParameterNameSegment"),
                            Ref("EqualsSegment"),
                            OneOf(Ref("LiteralGrammar"), Ref("ObjectReferenceSegment")),
                        ),
                    ),
                ),
            ),
            Sequence("UNSET", Delimited(Ref("ParameterNameSegment"))),
        ),
    )


class CreateRoleStatementSegment(ansi.CreateRoleStatementSegment):
    """A `CREATE ROLE` statement.

    Redefined because it's much simpler than postgres.
    https://docs.snowflake.com/en/sql-reference/sql/create-role.html
    """

    match_grammar = Sequence(
        OneOf(
            Sequence(
                "CREATE",
                Ref("AlterOrReplaceGrammar", optional=True),
                "ROLE",
                Ref("IfNotExistsGrammar", optional=True),
            ),
            Sequence("DEFINE", "ROLE"),
        ),
        Ref("RoleReferenceSegment"),
        Ref(
            "CommentEqualsClauseSegment",
            optional=True,
        ),
    )


class CreateDatabaseRoleStatementSegment(BaseSegment):
    """A `CREATE DATABASE ROLE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-database-role
    """

    type = "create_database_role_statement"
    match_grammar = Sequence(
        OneOf(
            Sequence(
                "CREATE",
                Ref("AlterOrReplaceGrammar", optional=True),
                "DATABASE",
                "ROLE",
                Ref("IfNotExistsGrammar", optional=True),
            ),
            Sequence("DEFINE", "DATABASE", "ROLE"),
        ),
        Ref("DatabaseRoleReferenceSegment"),
        Ref(
            "CommentEqualsClauseSegment",
            optional=True,
        ),
    )


class CreateApplicationRoleStatementSegment(BaseSegment):
    """A `CREATE APPLICATION ROLE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-application-role
    """

    type = "create_application_role_statement"
    match_grammar = Sequence(
        OneOf(
            Sequence(
                "CREATE",
                Ref("AlterOrReplaceGrammar", optional=True),
                "APPLICATION",
                "ROLE",
                Ref("IfNotExistsGrammar", optional=True),
            ),
            Sequence("DEFINE", "APPLICATION", "ROLE"),
        ),
        Ref("ApplicationRoleReferenceSegment"),
        Ref(
            "CommentEqualsClauseSegment",
            optional=True,
        ),
    )


class ResourceMonitorOptionsSegment(BaseSegment):
    """A `RESOURCE MONITOR` options statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-resource-monitor
    https://docs.snowflake.com/en/sql-reference/sql/alter-resource-monitor
    """

    type = "resource_monitor_options"
    match_grammar = AnySetOf(
        Sequence(
            "CREDIT_QUOTA",
            Ref("EqualsSegment"),
            Ref("IntegerSegment"),
            optional=True,
        ),
        Sequence(
            "FREQUENCY",
            Ref("EqualsSegment"),
            OneOf("MONTHLY", "DAILY", "WEEKLY", "YEARLY", "NEVER"),
            optional=True,
        ),
        Sequence(
            "START_TIMESTAMP",
            Ref("EqualsSegment"),
            OneOf(Ref("QuotedLiteralSegment"), "IMMEDIATELY"),
            optional=True,
        ),
        Sequence(
            "END_TIMESTAMP",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "NOTIFY_USERS",
            Ref("EqualsSegment"),
            Bracketed(
                Delimited(
                    Ref("ObjectReferenceSegment"),
                ),
            ),
            optional=True,
        ),
        Sequence(
            "TRIGGERS",
            AnyNumberOf(
                Sequence(
                    "ON",
                    Ref("IntegerSegment"),
                    "PERCENT",
                    "DO",
                    OneOf("SUSPEND", "SUSPEND_IMMEDIATE", "NOTIFY"),
                ),
            ),
            optional=True,
        ),
    )


class CreateResourceMonitorStatementSegment(BaseSegment):
    """A `CREATE RESOURCE MONITOR` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-resource-monitor
    """

    type = "create_resource_monitor_statement"
    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Sequence("RESOURCE", "MONITOR"),
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        "WITH",
        Ref("ResourceMonitorOptionsSegment"),
    )


class AlterResourceMonitorStatementSegment(BaseSegment):
    """An `ALTER RESOURCE MONITOR` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-resource-monitor
    """

    type = "alter_resource_monitor_statement"
    match_grammar = Sequence(
        "ALTER",
        Sequence("RESOURCE", "MONITOR"),
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        "SET",
        Ref("ResourceMonitorOptionsSegment"),
    )


class DropResourceMonitorStatementSegment(BaseSegment):
    """A `DROP RESOURCE MONITOR` statement.

    https://docs.snowflake.com/en/sql-reference/sql/drop-resource-monitor
    """

    type = "drop_resource_monitor_statement"
    match_grammar = Sequence(
        "DROP",
        Sequence("RESOURCE", "MONITOR"),
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
    )


class ExplainStatementSegment(ansi.ExplainStatementSegment):
    """An `Explain` statement.

    EXPLAIN [ USING { TABULAR | JSON | TEXT } ] <statement>

    https://docs.snowflake.com/en/sql-reference/sql/explain.html
    """

    match_grammar = Sequence(
        "EXPLAIN",
        Sequence(
            "USING",
            OneOf("TABULAR", "JSON", "TEXT"),
            optional=True,
        ),
        ansi.ExplainStatementSegment.explainable_stmt,
    )


class AlterSessionStatementSegment(BaseSegment):
    """Snowflake's ALTER SESSION statement.

    ```
    ALTER SESSION SET <param_name> = <param_value>;
    ALTER SESSION UNSET <param_name>, [ , <param_name> , ... ];
    ```

    https://docs.snowflake.com/en/sql-reference/sql/alter-session.html
    """

    type = "alter_session_statement"

    match_grammar = Sequence(
        "ALTER",
        "SESSION",
        OneOf(
            Ref("AlterSessionSetClauseSegment"),
            Ref("AlterSessionUnsetClauseSegment"),
        ),
    )


class AlterSessionSetClauseSegment(BaseSegment):
    """Snowflake's ALTER SESSION SET clause.

    ```
    [ALTER SESSION] SET <param_name> = <param_value>;
    ```

    https://docs.snowflake.com/en/sql-reference/sql/alter-session.html
    """

    type = "alter_session_set_statement"

    match_grammar = Sequence(
        "SET",
        Ref("ParameterNameSegment"),
        Ref("EqualsSegment"),
        OneOf(
            Ref("BooleanLiteralGrammar"),
            Ref("QuotedLiteralSegment"),
            Ref("NumericLiteralSegment"),
        ),
    )


class AlterSessionUnsetClauseSegment(BaseSegment):
    """Snowflake's ALTER SESSION UNSET clause.

    ```
    [ALTER SESSION] UNSET <param_name>, [ , <param_name> , ... ];
    ```

    https://docs.snowflake.com/en/sql-reference/sql/alter-session.html
    """

    type = "alter_session_unset_clause"

    match_grammar = Sequence(
        "UNSET",
        Delimited(Ref("ParameterNameSegment")),
    )


class AlterTaskStatementSegment(BaseSegment):
    """Snowflake's ALTER TASK statement.

    ```
    ALTER TASK [IF EXISTS] <name> RESUME;
    ALTER TASK [IF EXISTS] <name> SUSPEND;
    ALTER TASK [IF EXISTS] <name> REMOVE AFTER <value>;
    ALTER TASK [IF EXISTS] <name> ADD AFTER <value>;
    ALTER TASK [IF EXISTS] <name> SET
        [WAREHOUSE = <value>]
        [SCHEDULE = <value>]
        [ALLOW_OVERLAPPING_EXECUTION = TRUE|FALSE];
    ALTER TASK [IF EXISTS] <name> SET
        <param_name> = <param_value> [ , <param_name> = <param_value> , ...];
    ALTER TASK [IF EXISTS] <name> UNSET <param_name> [ , <param_name> , ... ];
    ALTER TASK [IF EXISTS] <name> MODIFY AS <sql>;
    ALTER TASK [IF EXISTS] <name> MODIFY WHEN <boolean>;
    ```

    https://docs.snowflake.com/en/sql-reference/sql/alter-task.html
    """

    type = "alter_task_statement"

    match_grammar = Sequence(
        "ALTER",
        "TASK",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            "RESUME",
            "SUSPEND",
            Sequence("REMOVE", "AFTER", Delimited(Ref("ObjectReferenceSegment"))),
            Sequence("ADD", "AFTER", Delimited(Ref("ObjectReferenceSegment"))),
            Ref("AlterTaskSpecialSetClauseSegment"),
            Ref("AlterTaskSetClauseSegment"),
            Ref("AlterTaskUnsetClauseSegment"),
            Sequence("SET", Ref("TagEqualsSegment")),
            Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
            Sequence(
                "MODIFY",
                "AS",
                OneOf(
                    ansi.ExplainStatementSegment.explainable_stmt,
                    # The task body may also be a Snowflake Scripting block or
                    # any other statement accepted by CREATE TASK.
                    Ref("StatementSegment"),
                ),
            ),
            Sequence("MODIFY", "WHEN", Ref("TaskExpressionSegment")),
            Sequence("REMOVE", "WHEN"),
        ),
    )


class AlterTaskSpecialSetClauseSegment(BaseSegment):
    """Snowflake's ALTER TASK special SET clause.

    ```
    [ALTER TASK <name>] SET
        [WAREHOUSE = <value>]
        [SCHEDULE = <value>]
        [ALLOW_OVERLAPPING_EXECUTION = TRUE|FALSE];
    ```

    https://docs.snowflake.com/en/sql-reference/sql/alter-task.html
    """

    type = "alter_task_special_set_clause"

    match_grammar = Sequence(
        "SET",
        AnySetOf(
            Sequence(
                "WAREHOUSE",
                Ref("EqualsSegment"),
                Ref("ObjectReferenceSegment"),
                optional=True,
            ),
            Sequence(
                "SCHEDULE",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("ReferencedVariableNameSegment"),
                ),
                optional=True,
            ),
            Sequence(
                "ALLOW_OVERLAPPING_EXECUTION",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
                optional=True,
            ),
            Sequence(
                "OVERLAP_POLICY",
                Ref("EqualsSegment"),
                OneOf("NO_OVERLAP", "ALLOW_CHILD_OVERLAP", "ALLOW_ALL_OVERLAP"),
                optional=True,
            ),
            Sequence(
                "CONTACT",
                Delimited(
                    Sequence(
                        Ref("PurposeGrammar"),
                        Ref("EqualsSegment"),
                        Ref("ObjectReferenceSegment"),
                    ),
                ),
                optional=True,
            ),
            AnyNumberOf(Ref("TaskIdentifierValuedParameterGrammar")),
            min_times=1,
        ),
    )


class AlterTaskSetClauseSegment(BaseSegment):
    """Snowflake's ALTER TASK SET clause.

    ```
    [ALTER TASK <name>] SET
        <param_name> = <param_value> [ , <param_name> = <param_value> , ...];
    ```

    https://docs.snowflake.com/en/sql-reference/sql/alter-task.html
    """

    type = "alter_task_set_clause"

    match_grammar = Sequence(
        "SET",
        Delimited(
            OneOf(
                Ref("TaskIdentifierValuedParameterGrammar"),
                Sequence(
                    Ref("ParameterNameSegment"),
                    Ref("EqualsSegment"),
                    OneOf(
                        Ref("BooleanLiteralGrammar"),
                        Ref("QuotedLiteralSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                ),
            ),
        ),
    )


class AlterTaskUnsetClauseSegment(BaseSegment):
    """Snowflake's ALTER TASK UNSET clause.

    ```
    [ALTER TASK <name>] UNSET <param_name> [ , <param_name> , ... ];
    ```

    https://docs.snowflake.com/en/sql-reference/sql/alter-task.html
    """

    type = "alter_task_unset_clause"

    match_grammar = Sequence(
        "UNSET",
        Delimited(Ref("ParameterNameSegment")),
    )


class ExecuteImmediateClauseSegment(BaseSegment):
    """Snowflake's EXECUTE IMMEDIATE clause.

    ```
    EXECUTE IMMEDIATE '<string_literal>'
        [ USING ( <bind_variable> [ , <bind_variable> ... ] ) ]

    EXECUTE IMMEDIATE <variable>
        [ USING ( <bind_variable> [ , <bind_variable> ... ] ) ]

    EXECUTE IMMEDIATE $<session_variable>
        [ USING ( <bind_variable> [ , <bind_variable> ... ] ) ]

    EXECUTE IMMEDIATE
        FROM { absoluteFilePath | relativeFilePath }
        [ USING ( <key> => <value> [ , <key> => <value> ... ] ) ]
    ```

    https://docs.snowflake.com/en/sql-reference/sql/execute-immediate
    https://docs.snowflake.com/en/sql-reference/sql/execute-immediate-from
    """

    type = "execute_immediate_clause"

    match_grammar = Sequence(
        "EXECUTE",
        "IMMEDIATE",
        OneOf(
            Sequence(
                "FROM",
                OneOf(
                    Ref("StorageLocation"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            # A string literal, session/local variable, or any expression
            # that evaluates to a SQL statement string (e.g. built up via
            # concatenation with `||`).
            Ref("ExpressionSegment"),
        ),
        Sequence(
            "USING",
            Bracketed(
                Delimited(
                    OneOf(
                        # The `EXECUTE IMMEDIATE FROM ...` form takes
                        # `key => value` template parameters rather than
                        # bind variables.
                        Ref("NamedParameterExpressionSegment"),
                        Ref("LocalVariableNameSegment"),
                    )
                )
            ),
            optional=True,
        ),
    )


class ExecuteAlertStatementSegment(BaseSegment):
    """Snowflake's `EXECUTE ALERT` statement.

    https://docs.snowflake.com/en/sql-reference/sql/execute-alert
    """

    type = "execute_alert_statement"
    match_grammar = Sequence(
        "EXECUTE",
        "ALERT",
        Ref("ObjectReferenceSegment"),
    )


class ExecuteTaskClauseSegment(BaseSegment):
    """Snowflake's EXECUTE TASK clause.

    ```
        EXECUTE TASK <name> [ USING CONFIG = <configuration_string> ]
        EXECUTE TASK <name> RETRY LAST
        EXECUTE TASK <name> RETRY GRAPH RUN GROUP '<graph_run_group_id>'
    ```

    https://docs.snowflake.com/en/sql-reference/sql/execute-task
    """

    type = "execute_task_clause"
    match_grammar = Sequence(
        "EXECUTE",
        "TASK",
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence(
                "USING",
                "CONFIG",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("DollarQuotedUDFBody"),
                ),
            ),
            Sequence("RETRY", "LAST"),
            Sequence(
                "RETRY",
                "GRAPH",
                "RUN",
                "GROUP",
                Ref("QuotedLiteralSegment"),
            ),
            optional=True,
        ),
    )


class ExecuteNotebookStatementSegment(BaseSegment):
    """A Snowflake `EXECUTE NOTEBOOK` statement.

    ```
        EXECUTE NOTEBOOK <name>( [ '<parameter_string>' [ , ... ] ] )
    ```

    https://docs.snowflake.com/en/sql-reference/sql/execute-notebook
    """

    type = "execute_notebook_statement"
    match_grammar = Sequence(
        "EXECUTE",
        "NOTEBOOK",
        Ref("ObjectReferenceSegment"),
        Bracketed(
            Delimited(Ref("QuotedLiteralSegment"), optional=True),
        ),
    )


############################
# MERGE
############################
class MergeUpdateClauseSegment(ansi.MergeUpdateClauseSegment):
    """`UPDATE` clause within the `MERGE` statement."""

    match_grammar = Sequence(
        "UPDATE",
        OneOf(
            Ref("SetClauseListSegment"),
            Sequence("ALL", "BY", "NAME"),
        ),
        Ref("WhereClauseSegment", optional=True),
    )


class MergeDeleteClauseSegment(ansi.MergeDeleteClauseSegment):
    """`DELETE` clause within the `MERGE` statement."""

    match_grammar = Sequence(
        "DELETE",
        Ref("WhereClauseSegment", optional=True),
    )


class MergeInsertClauseSegment(ansi.MergeInsertClauseSegment):
    """`INSERT` clause within the `MERGE` statement."""

    match_grammar = Sequence(
        "INSERT",
        OneOf(
            Sequence("ALL", "BY", "NAME"),
            Sequence(
                Indent,
                Ref("BracketedColumnReferenceListGrammar", optional=True),
                Dedent,
                Ref("ValuesClauseSegment", optional=True),
            ),
        ),
        Ref("WhereClauseSegment", optional=True),
    )


class DeleteStatementSegment(BaseSegment):
    """A `DELETE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/delete.html
    """

    type = "delete_statement"
    match_grammar = Sequence(
        "DELETE",
        "FROM",
        Indent,
        Ref("TableReferenceSegment"),
        Ref("AliasExpressionSegment", optional=True),
        Dedent,
        Sequence(
            "USING",
            Indent,
            Delimited(
                Sequence(
                    Ref("TableExpressionSegment"),
                    Ref("AliasExpressionSegment", optional=True),
                ),
            ),
            Dedent,
            optional=True,
        ),
        Ref("WhereClauseSegment", optional=True),
    )


class DescribeStatementSegment(BaseSegment):
    """`DESCRIBE` statement grammar.

    https://docs.snowflake.com/en/sql-reference/sql/desc.html
    """

    type = "describe_statement"
    match_grammar = Sequence(
        OneOf("DESCRIBE", "DESC"),
        OneOf(
            # https://docs.snowflake.com/en/sql-reference/sql/desc-agent
            Sequence(
                Sequence("AS", "RESOURCE", optional=True),
                "AGENT",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-alert
            Sequence(
                "ALERT",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-result.html
            Sequence(
                "RESULT",
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Sequence("LAST_QUERY_ID", Bracketed()),
                ),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-network-policy.html
            Sequence(
                "NETWORK",
                "POLICY",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-network-rule
            Sequence(
                "NETWORK",
                "RULE",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-share.html
            Sequence(
                "SHARE",
                Ref("ObjectReferenceSegment"),
                Sequence(
                    Ref("DotSegment"),
                    Ref("ObjectReferenceSegment"),
                    optional=True,
                ),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-user.html
            Sequence(
                "USER",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-compute-pool
            Sequence(
                "COMPUTE",
                "POOL",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "WAREHOUSE",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "DATABASE",
                Ref("DatabaseReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-git-repository
            Sequence(
                "GIT",
                "REPOSITORY",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-integration.html
            # https://docs.snowflake.com/en/sql-reference/sql/desc-catalog-integration
            Sequence(
                OneOf(
                    "API",
                    "CATALOG",
                    Sequence("EXTERNAL", "ACCESS"),
                    "NOTIFICATION",
                    "SECURITY",
                    "STORAGE",
                    optional=True,
                ),
                "INTEGRATION",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-secret
            Sequence(
                "SECRET",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-session-policy.html
            Sequence(
                "SESSION",
                "POLICY",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "SCHEMA",
                Ref("SchemaReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-table.html
            Sequence(
                "TABLE",
                Ref("TableReferenceSegment"),
                Sequence(
                    "TYPE",
                    Ref("EqualsSegment"),
                    OneOf("COLUMNS", "STAGE"),
                    optional=True,
                ),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-event-table
            # https://docs.snowflake.com/en/sql-reference/sql/desc-iceberg-table
            # https://docs.snowflake.com/en/sql-reference/sql/desc-dynamic-table
            Sequence(
                OneOf("DYNAMIC", "EVENT", "ICEBERG"),
                "TABLE",
                Ref("TableReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-external-table.html
            Sequence(
                "EXTERNAL",
                "TABLE",
                Ref("TableReferenceSegment"),
                Sequence(
                    "TYPE",
                    Ref("EqualsSegment"),
                    OneOf("COLUMNS", "STAGE"),
                    optional=True,
                ),
            ),
            Sequence(
                "EXTERNAL",
                "VOLUME",
                Ref("ExternalVolumeReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-view.html
            Sequence(
                "VIEW",
                Ref("TableReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-materialized-view.html
            Sequence(
                "MATERIALIZED",
                "VIEW",
                Ref("TableReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-sequence.html
            Sequence(
                "SEQUENCE",
                Ref("SequenceReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-masking-policy.html
            Sequence(
                "MASKING",
                "POLICY",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-row-access-policy.html
            Sequence(
                "ROW",
                "ACCESS",
                "POLICY",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-aggregation-policy
            Sequence(
                "AGGREGATION",
                "POLICY",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-projection-policy
            Sequence(
                "PROJECTION",
                "POLICY",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-storage-lifecycle-policy
            Sequence(
                "STORAGE",
                "LIFECYCLE",
                "POLICY",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-file-format.html
            Sequence(
                "FILE",
                "FORMAT",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-stage.html
            Sequence(
                "STAGE",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-pipe.html
            Sequence(
                "PIPE",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-stream.html
            Sequence(
                "STREAM",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "STREAMLIT",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-task.html
            Sequence(
                "TASK",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-function.html
            Sequence(
                "FUNCTION",
                Ref("FunctionNameSegment"),
                Bracketed(
                    Delimited(
                        Ref("DatatypeSegment"),
                        optional=True,
                    ),
                ),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-procedure.html
            Sequence(
                "PROCEDURE",
                Ref("FunctionNameSegment"),
                Bracketed(
                    Delimited(
                        Ref("DatatypeSegment"),
                        optional=True,
                    ),
                ),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-password-policy
            Sequence(
                "PASSWORD",
                "POLICY",
                Ref("PasswordPolicyReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-cortex-search
            Sequence(
                "CORTEX",
                "SEARCH",
                "SERVICE",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-dcm-project
            Sequence(
                "DCM",
                "PROJECT",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-dbt-project
            Sequence(
                "DBT",
                "PROJECT",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/create-mcp-server
            Sequence(
                "MCP",
                "SERVER",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-authentication-policy
            # https://docs.snowflake.com/en/sql-reference/sql/desc-join-policy
            # https://docs.snowflake.com/en/sql-reference/sql/desc-packages-policy
            # https://docs.snowflake.com/en/sql-reference/sql/desc-privacy-policy
            Sequence(
                OneOf("AUTHENTICATION", "JOIN", "PACKAGES", "PRIVACY"),
                "POLICY",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-notebook
            Sequence(
                "NOTEBOOK",
                Ref("ObjectReferenceSegment"),
            ),
            # https://docs.snowflake.com/en/sql-reference/sql/desc-semantic-view
            Sequence(
                "SEMANTIC",
                "VIEW",
                Ref("ObjectReferenceSegment"),
            ),
        ),
    )


class TransactionStatementSegment(ansi.TransactionStatementSegment):
    """`BEGIN`, `START TRANSACTION`, `COMMIT`, AND `ROLLBACK` statement grammar.

    Overwrites ANSI to match correct Snowflake grammar.

    https://docs.snowflake.com/en/sql-reference/sql/begin.html
    https://docs.snowflake.com/en/sql-reference/sql/commit.html
    https://docs.snowflake.com/en/sql-reference/sql/rollback.html

    NOTE: "END" is not currently a supported keyword here.
    """

    match_grammar = OneOf(
        Sequence(
            "BEGIN",
            OneOf("WORK", "TRANSACTION", optional=True),
            Sequence("NAME", Ref("ObjectReferenceSegment"), optional=True),
        ),
        Sequence(
            "START",
            "TRANSACTION",
            Sequence("NAME", Ref("ObjectReferenceSegment"), optional=True),
        ),
        Sequence(
            "COMMIT",
            Sequence("WORK", optional=True),
        ),
        "ROLLBACK",
    )


class TruncateStatementSegment(ansi.TruncateStatementSegment):
    """`TRUNCATE TABLE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/truncate-table.html
    """

    match_grammar = Sequence(
        "TRUNCATE",
        Ref.keyword("TABLE", optional=True),
        Indent,
        Ref("IfExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        Dedent,
    )


class UnsetStatementSegment(BaseSegment):
    """An `UNSET` statement.

    https://docs.snowflake.com/en/sql-reference/sql/unset.html
    """

    type = "unset_statement"

    match_grammar = Sequence(
        "UNSET",
        OneOf(
            Ref("LocalVariableNameSegment"),
            Bracketed(
                Delimited(
                    Ref("LocalVariableNameSegment"),
                ),
            ),
        ),
    )


class UndropStatementSegment(BaseSegment):
    """`UNDROP` statement.

    AGENT: https://docs.snowflake.com/en/sql-reference/sql/undrop-agent
    DATABASE: https://docs.snowflake.com/en/sql-reference/sql/undrop-database.html
    SCHEMA: https://docs.snowflake.com/en/sql-reference/sql/undrop-schema.html
    TABLE: https://docs.snowflake.com/en/sql-reference/sql/undrop-table.html
    DYNAMIC TABLE: https://docs.snowflake.com/en/sql-reference/sql/undrop-dynamic-table
    ICEBERG TABLE: https://docs.snowflake.com/en/sql-reference/sql/undrop-iceberg-table
    """

    type = "undrop_statement"
    match_grammar = Sequence(
        "UNDROP",
        OneOf(
            Sequence(
                "AGENT",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "DATABASE",
                Ref("DatabaseReferenceSegment"),
            ),
            Sequence(
                "SCHEMA",
                Ref("SchemaReferenceSegment"),
            ),
            Sequence(
                OneOf("DYNAMIC", "ICEBERG", optional=True),
                "TABLE",
                Ref("TableReferenceSegment"),
            ),
            Sequence(
                "EXTERNAL",
                "VOLUME",
                Ref("ExternalVolumeReferenceSegment"),
            ),
        ),
    )


class CommentStatementSegment(BaseSegment):
    """`COMMENT` statement grammar.

    https://docs.snowflake.com/en/sql-reference/sql/comment.html

    N.B. this applies to all objects, so there may be some I've missed
    here so add any others to the OneOf grammar below.
    """

    type = "comment_statement"
    match_grammar = Sequence(
        "COMMENT",
        Ref("IfExistsGrammar", optional=True),
        "ON",
        OneOf(
            "COLUMN",
            "TABLE",
            "VIEW",
            "SCHEMA",
            "DATABASE",
            "WAREHOUSE",
            "USER",
            "STAGE",
            "FUNCTION",
            "PROCEDURE",
            "SEQUENCE",
            "SHARE",
            "PIPE",
            "STREAM",
            "STREAMLIT",
            "TASK",
            Sequence(
                "NETWORK",
                "POLICY",
            ),
            Sequence(
                OneOf(
                    "API",
                    "NOTIFICATION",
                    "SECURITY",
                    "STORAGE",
                ),
                "INTEGRATION",
            ),
            Sequence(
                "SESSION",
                "POLICY",
            ),
            Sequence(
                "EXTERNAL",
                "TABLE",
            ),
            Sequence(
                "MATERIALIZED",
                "VIEW",
            ),
            Sequence(
                "MASKING",
                "POLICY",
            ),
            Sequence(
                "ROW",
                "ACCESS",
                "POLICY",
            ),
            Sequence(
                "FILE",
                "FORMAT",
            ),
        ),
        Ref("ObjectReferenceSegment"),
        "IS",
        Ref("QuotedLiteralSegment"),
    )


class UseStatementSegment(ansi.UseStatementSegment):
    """A `USE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/use.html
    """

    match_grammar = Sequence(
        "USE",
        OneOf(
            Sequence("ROLE", Ref("ObjectReferenceSegment")),
            Sequence("WAREHOUSE", Ref("ObjectReferenceSegment")),
            Sequence(
                Ref.keyword("DATABASE", optional=True),
                Ref("DatabaseReferenceSegment"),
            ),
            Sequence(
                Ref.keyword("SCHEMA", optional=True),
                Ref("SchemaReferenceSegment"),
            ),
            Sequence(
                "SECONDARY",
                "ROLES",
                OneOf(
                    "ALL",
                    "NONE",
                ),
            ),
        ),
    )


class CallStatementSegment(BaseSegment):
    """`CALL` statement.

    https://docs.snowflake.com/en/sql-reference/sql/call.html
    """

    type = "call_statement"
    match_grammar = Sequence(
        "CALL",
        Sequence(
            Ref("FunctionNameSegment"),
            Ref("FunctionContentsSegment"),
        ),
        Sequence(
            "INTO",
            Ref("BindVariableSegment"),
            optional=True,
        ),
    )


class LimitClauseSegment(ansi.LimitClauseSegment):
    """A `LIMIT` clause.

    https://docs.snowflake.com/en/sql-reference/constructs/limit.html
    """

    match_grammar = OneOf(
        Sequence(
            "LIMIT",
            Indent,
            Ref("LimitLiteralGrammar"),
            Dedent,
            Sequence(
                "OFFSET",
                Indent,
                Ref("LimitLiteralGrammar"),
                Dedent,
                optional=True,
            ),
        ),
        Sequence(
            Sequence(
                "OFFSET",
                Indent,
                Ref("LimitLiteralGrammar"),
                OneOf(
                    "ROW",
                    "ROWS",
                    optional=True,
                ),
                Dedent,
                optional=True,
            ),
            "FETCH",
            Indent,
            OneOf(
                "FIRST",
                "NEXT",
                optional=True,
            ),
            Ref("LimitLiteralGrammar"),
            OneOf(
                "ROW",
                "ROWS",
                optional=True,
            ),
            Ref.keyword("ONLY", optional=True),
            Dedent,
        ),
    )


class FetchClauseSegment(ansi.FetchClauseSegment):
    """A `FETCH` clause.

    Snowflake supports `FETCH ... ONLY` but not `WITH TIES` (whose `TIES`
    keyword this dialect doesn't register).

    https://docs.snowflake.com/en/sql-reference/constructs/limit
    """

    match_grammar: Matchable = Sequence(
        "FETCH",
        OneOf(
            "FIRST",
            "NEXT",
        ),
        OneOf(
            Ref("NumericLiteralSegment"),
            Ref("ExpressionSegment", exclude=Ref.keyword("ROW")),
            optional=True,
        ),
        OneOf("ROW", "ROWS"),
        "ONLY",
    )


class OrderByClauseSegment(ansi.OrderByClauseSegment):
    """An `ORDER BY` clause.

    https://docs.snowflake.com/en/sql-reference/constructs/order-by.html
    """

    match_grammar = Sequence(
        "ORDER",
        "BY",
        Indent,
        Delimited(
            Sequence(
                OneOf(
                    # Can `ORDER BY ALL` to sort by every column in the SELECT list
                    "ALL",
                    Ref("BooleanLiteralGrammar"),
                    Ref("ColumnReferenceSegment"),
                    # Can `ORDER BY 1`
                    Ref("NumericLiteralSegment"),
                    # Can order by an expression
                    Ref("ExpressionSegment"),
                ),
                OneOf("ASC", "DESC", optional=True),
                Sequence("NULLS", OneOf("FIRST", "LAST"), optional=True),
            ),
            terminators=[Ref("LimitClauseSegment"), Ref("FrameClauseUnitGrammar")],
        ),
        Dedent,
    )


class FrameClauseSegment(ansi.FrameClauseSegment):
    """A frame clause for window functions.

    https://docs.snowflake.com/en/sql-reference/functions-analytic.html#window-frame-syntax-and-usage
    """

    type = "frame_clause"

    _frame_extent = OneOf(
        Sequence("CURRENT", "ROW"),
        Sequence(
            OneOf(
                Ref("NumericLiteralSegment"),
                Ref("ReferencedVariableNameSegment"),
                Sequence("INTERVAL", Ref("QuotedLiteralSegment")),
                "UNBOUNDED",
            ),
            OneOf("PRECEDING", "FOLLOWING"),
        ),
    )

    match_grammar: Matchable = Sequence(
        Ref("FrameClauseUnitGrammar"),
        OneOf(_frame_extent, Sequence("BETWEEN", _frame_extent, "AND", _frame_extent)),
    )


class DropProcedureStatementSegment(BaseSegment):
    """A snowflake `DROP PROCEDURE ...` statement.

    https://docs.snowflake.com/en/sql-reference/sql/drop-procedure.html
    """

    type = "drop_procedure_statement"
    match_grammar = Sequence(
        "DROP",
        "PROCEDURE",
        Ref("IfExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
        Ref("FunctionParameterListGrammar"),
    )


class DropExternalTableStatementSegment(BaseSegment):
    """A snowflake `DROP EXTERNAL TABLE ...` statement.

    https://docs.snowflake.com/en/sql-reference/sql/drop-external-table.html
    """

    type = "drop_external_table_statement"
    match_grammar = Sequence(
        "DROP",
        "EXTERNAL",
        "TABLE",
        Ref("IfExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class DropFunctionStatementSegment(BaseSegment):
    """A `DROP FUNCTION` statement."""

    type = "drop_function_statement"

    match_grammar = Sequence(
        "DROP",
        Ref.keyword("EXTERNAL", optional=True),
        "FUNCTION",
        Ref("IfExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
        Ref("FunctionSignatureParameterListSegment"),
    )


class DropMaterializedViewStatementSegment(BaseSegment):
    """A snowflake `DROP MATERIALIZED VIEW ...` statement.

    https://docs.snowflake.com/en/sql-reference/sql/drop-materialized-view.html
    """

    type = "drop_materialized_view_statement"
    match_grammar = Sequence(
        "DROP",
        "MATERIALIZED",
        "VIEW",
        Ref("IfExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
    )


class DropObjectStatementSegment(BaseSegment):
    """A snowflake `DROP <object> ...` statement.

    https://docs.snowflake.com/en/sql-reference/sql/drop.html
    """

    type = "drop_object_statement"
    match_grammar = Sequence(
        "DROP",
        OneOf(
            Sequence(
                OneOf(
                    Sequence("AGGREGATION", "POLICY"),
                    "ALERT",
                    Sequence("COMPUTE", "POOL"),
                    "CONNECTION",
                    Sequence("CORTEX", "SEARCH", "SERVICE"),
                    Sequence("FILE", "FORMAT"),
                    Sequence("GIT", "REPOSITORY"),
                    Sequence("IMAGE", "REPOSITORY"),
                    Sequence("MCP", "SERVER"),
                    Sequence(
                        OneOf(
                            "API",
                            "CATALOG",
                            Sequence("EXTERNAL", "ACCESS"),
                            "NOTIFICATION",
                            "SECURITY",
                            "STORAGE",
                            optional=True,
                        ),
                        "INTEGRATION",
                    ),
                    Sequence("NETWORK", "RULE"),
                    "NOTEBOOK",
                    "PIPE",
                    Sequence("PROJECTION", "POLICY"),
                    Sequence("ROW", "ACCESS", "POLICY"),
                    "SECRET",
                    Sequence("STORAGE", "LIFECYCLE", "POLICY"),
                    "STAGE",
                    "STREAM",
                    "STREAMLIT",
                    "TAG",
                    "TASK",
                ),
                Ref("IfExistsGrammar", optional=True),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                OneOf(Sequence("RESOURCE", "MONITOR"), "SHARE"),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                OneOf(
                    Sequence("MANAGED", "ACCOUNT"),
                    Sequence("MASKING", "POLICY"),
                ),
                Ref("SingleIdentifierGrammar"),
            ),
            Sequence(
                OneOf(
                    Sequence("NETWORK", "POLICY"),
                ),
                Ref("IfExistsGrammar", optional=True),
                Ref("SingleIdentifierGrammar"),
            ),
            Sequence(
                OneOf("WAREHOUSE", Sequence("SESSION", "POLICY")),
                Ref("IfExistsGrammar", optional=True),
                Ref("SingleIdentifierGrammar"),
            ),
            Sequence(
                "SEQUENCE",
                Ref("IfExistsGrammar", optional=True),
                Ref("ObjectReferenceSegment"),
                Ref("DropBehaviorGrammar", optional=True),
            ),
        ),
    )


class ListStatementSegment(BaseSegment):
    """A snowflake `LIST @<stage> ...` statement.

    https://docs.snowflake.com/en/sql-reference/sql/list.html
    """

    type = "list_statement"

    match_grammar = Sequence(
        OneOf("LIST", "LS"),
        Ref("StagePath"),
        Sequence(
            "PATTERN", Ref("EqualsSegment"), Ref("QuotedLiteralSegment"), optional=True
        ),
    )


class GetStatementSegment(BaseSegment):
    """A snowflake `GET @<stage> ...` statement.

    https://docs.snowflake.com/en/sql-reference/sql/get.html
    """

    type = "get_statement"

    match_grammar = Sequence(
        "GET",
        Ref("StagePath"),
        OneOf(
            Ref("UnquotedFilePath"),
            Ref("QuotedLiteralSegment"),
        ),
        AnySetOf(
            Sequence(
                "PARALLEL",
                Ref("EqualsSegment"),
                Ref("IntegerSegment"),
            ),
            Sequence(
                "PATTERN",
                Ref("EqualsSegment"),
                OneOf(
                    Ref("QuotedLiteralSegment"), Ref("ReferencedVariableNameSegment")
                ),
            ),
        ),
    )


class PutStatementSegment(BaseSegment):
    """A snowflake `PUT ...` statement.

    https://docs.snowflake.com/en/sql-reference/sql/put.html
    """

    type = "put_statement"

    match_grammar = Sequence(
        "PUT",
        OneOf(
            Ref("UnquotedFilePath"),
            Ref("QuotedLiteralSegment"),
        ),
        Ref("StagePath"),
        AnySetOf(
            Sequence(
                "PARALLEL",
                Ref("EqualsSegment"),
                Ref("IntegerSegment"),
            ),
            Sequence(
                "AUTO_COMPRESS",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
            Sequence(
                "SOURCE_COMPRESSION", Ref("EqualsSegment"), Ref("CompressionType")
            ),
            Sequence(
                "OVERWRITE",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
        ),
    )


class RemoveStatementSegment(BaseSegment):
    """A snowflake `REMOVE @<stage> ...` statement.

    https://docs.snowflake.com/en/sql-reference/sql/remove.html
    """

    type = "remove_statement"

    match_grammar = Sequence(
        OneOf(
            "REMOVE",
            "RM",
        ),
        Ref("StagePath"),
        Sequence(
            "PATTERN",
            Ref("EqualsSegment"),
            OneOf(Ref("QuotedLiteralSegment"), Ref("ReferencedVariableNameSegment")),
            optional=True,
        ),
    )


class SetOperatorSegment(ansi.SetOperatorSegment):
    """A set operator such as Union, Minus, Except or Intersect."""

    type = "set_operator"
    match_grammar: Matchable = OneOf(
        Sequence(
            "UNION",
            OneOf("DISTINCT", "ALL", optional=True),
            Sequence(
                "BY",
                "NAME",
                optional=True,
            ),
        ),
        Sequence(
            OneOf(
                "INTERSECT",
                "EXCEPT",
            ),
            Ref.keyword("ALL", optional=True),
        ),
        "MINUS",
    )


class ArrayTypeSegment(ansi.ArrayTypeSegment):
    """Prefix for array literals specifying the type."""

    type = "array_type"
    match_grammar = Sequence(
        "ARRAY",
        Ref("ArrayTypeSchemaSegment", optional=True),
    )


class ArrayTypeSchemaSegment(ansi.ArrayTypeSegment):
    """Prefix for array literals specifying the type."""

    type = "array_type_schema"
    match_grammar = Bracketed(
        Ref("DatatypeSegment"),
        Sequence("NOT", "NULL", optional=True),
    )


class ObjectTypeSegment(BaseSegment):
    """Structured OBJECT datatype."""

    type = "object_type"
    match_grammar = Sequence(
        "OBJECT",
        Ref("ObjectTypeSchemaSegment"),
    )


class ObjectTypeSchemaSegment(BaseSegment):
    """Schema for a structured OBJECT datatype."""

    type = "object_type_schema"
    match_grammar = Bracketed(
        Delimited(
            Sequence(
                Ref("SingleIdentifierGrammar"),
                Ref("DatatypeSegment"),
                Sequence("NOT", "NULL", optional=True),
            ),
        ),
    )


class VectorTypeSegment(BaseSegment):
    """VECTOR datatype.

    https://docs.snowflake.com/en/sql-reference/data-types-vector
    """

    type = "vector_type"
    match_grammar = Sequence(
        "VECTOR",
        Bracketed(
            Ref("DatatypeSegment"),
            Ref("CommaSegment"),
            Ref("NumericLiteralSegment"),
        ),
    )


class DatatypeSegment(ansi.DatatypeSegment):
    """A Snowflake data type segment."""

    match_grammar = OneOf(
        Ref("ObjectTypeSegment"),
        Ref("VectorTypeSegment"),
        ansi.DatatypeSegment.match_grammar,
    )


class ShorthandCastSegment(BaseSegment):
    """A casting operation using '::'."""

    type = "cast_expression"
    match_grammar: Matchable = Sequence(
        OneOf(
            Ref("Expression_D_Grammar"),
            Ref("CaseExpressionSegment"),
        ),
        AnyNumberOf(
            Sequence(
                Ref("CastOperatorSegment"),
                Ref("DatatypeSegment"),
                OneOf(
                    Ref("TimeZoneGrammar"),
                    AnyNumberOf(
                        Ref("ArrayAccessorSegment"),
                    ),
                    AnyNumberOf(
                        Ref("SemiStructuredAccessorSegment"),
                    ),
                    optional=True,
                ),
            ),
            min_times=1,
        ),
    )


class AlterDatabaseSegment(BaseSegment):
    """An `ALTER DATABASE` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-database
    """

    type = "alter_database_statement"

    match_grammar = Sequence(
        "ALTER",
        "DATABASE",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            # ALTER DATABASE [ IF EXISTS ] <name> RENAME TO <new_db_name>
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            # ALTER DATABASE [ IF EXISTS ] <name> SWAP WITH <target_db_name>
            Sequence("SWAP", "WITH", Ref("ObjectReferenceSegment")),
            # ALTER DATABASE [ IF EXISTS ] <name> SET ...
            Sequence(
                "SET",
                AnySetOf(
                    Sequence(
                        "DATA_RETENTION_TIME_IN_DAYS",
                        Ref("EqualsSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                    Sequence(
                        "MAX_DATA_EXTENSION_TIME_IN_DAYS",
                        Ref("EqualsSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                    Sequence(
                        "EXTERNAL_VOLUME",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "CATALOG",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "REPLACE_INVALID_CHARACTERS",
                        Ref("EqualsSegment"),
                        Ref("BooleanLiteralGrammar"),
                    ),
                    Sequence(
                        "DEFAULT_DDL_COLLATION",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "DEFAULT_NOTEBOOK_COMPUTE_POOL_CPU",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "DEFAULT_NOTEBOOK_COMPUTE_POOL_GPU",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "OBJECT_VISIBILITY",
                        Ref("EqualsSegment"),
                        OneOf("PRIVILEGED", Ref("DollarQuotedUDFBody")),
                    ),
                    Ref("LogLevelEqualsSegment"),
                    Ref("MetricLevelEqualsSegment"),
                    Ref("TraceLevelEqualsSegment"),
                    Sequence(
                        "STORAGE_SERIALIZATION_POLICY",
                        Ref("EqualsSegment"),
                        OneOf("COMPATIBLE", "OPTIMIZED"),
                    ),
                    Sequence(
                        "EVENT_TABLE",
                        Ref("EqualsSegment"),
                        Ref("ObjectReferenceSegment"),
                    ),
                    Ref("CommentEqualsClauseSegment"),
                    Sequence(
                        "CATALOG_SYNC",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "REPLICABLE_WITH_FAILOVER_GROUPS",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "BASE_LOCATION_PREFIX",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "DEFAULT_STREAMLIT_NOTEBOOK_WAREHOUSE",
                        Ref("EqualsSegment"),
                        Ref("ObjectReferenceSegment"),
                    ),
                    Sequence(
                        "CLASSIFICATION_PROFILE",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "CONTACT",
                        Delimited(
                            Sequence(
                                Ref("PurposeGrammar"),
                                Ref("EqualsSegment"),
                                Ref("ObjectReferenceSegment"),
                            ),
                        ),
                    ),
                    Sequence(
                        "ENABLE_DATA_COMPACTION",
                        Ref("EqualsSegment"),
                        Ref("BooleanLiteralGrammar"),
                    ),
                    Sequence(
                        "DATA_QUALITY_MONITORING_SETTINGS",
                        Ref("EqualsSegment"),
                        Ref("DollarQuotedUDFBody"),
                    ),
                ),
            ),
            # ALTER DATABASE [ IF EXISTS ] <name> UNSET ...
            Sequence(
                "UNSET",
                Delimited(
                    "DATA_RETENTION_TIME_IN_DAYS",
                    "MAX_DATA_EXTENSION_TIME_IN_DAYS",
                    "EXTERNAL_VOLUME",
                    "CATALOG",
                    "DEFAULT_DDL_COLLATION",
                    "DEFAULT_NOTEBOOK_COMPUTE_POOL_CPU",
                    "DEFAULT_NOTEBOOK_COMPUTE_POOL_GPU",
                    "OBJECT_VISIBILITY",
                    "STORAGE_SERIALIZATION_POLICY",
                    Sequence(
                        "EVENT_TABLE",
                        Ref("EqualsSegment"),
                        Ref("ObjectReferenceSegment"),
                    ),
                    "COMMENT",
                    "CATALOG_SYNC",
                    "REPLICABLE_WITH_FAILOVER_GROUPS",
                    "BASE_LOCATION_PREFIX",
                    "DEFAULT_STREAMLIT_NOTEBOOK_WAREHOUSE",
                    "CLASSIFICATION_PROFILE",
                    Sequence("CONTACT", Ref("PurposeGrammar")),
                    "ENABLE_DATA_COMPACTION",
                ),
            ),
            # ALTER DATABASE <name>
            # SET TAG <tag_name> = '<tag_value>' [ , <tag_name> = '<tag_value>' ... ]
            Sequence("SET", Ref("TagEqualsSegment")),
            # ALTER DATABASE <name> UNSET TAG <tag_name> [ , <tag_name> ... ]
            Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
        ),
    )


class AlterMaskingPolicySegment(BaseSegment):
    """An `ALTER MASKING POLICY` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-masking-policy
    """

    type = "alter_masking_policy"

    match_grammar = Sequence(
        "ALTER",
        "MASKING",
        "POLICY",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence(
                "SET",
                "BODY",
                Ref("FunctionAssignerSegment"),
                Ref("ExpressionSegment"),
            ),
            Sequence("SET", Ref("TagEqualsSegment")),
            Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
            Sequence(
                "SET", "COMMENT", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")
            ),
            Sequence("UNSET", "COMMENT"),
        ),
    )


def _scripting_loop_body(terminator) -> tuple:
    """The statement list shared by the Snowflake Scripting loop segments.

    The loop segments differ only in their opening and closing keywords, so
    they share the body: one or more delimited statements, terminated by the
    closing keywords of the given loop type.
    """
    return (
        AnyNumberOf(
            Sequence(
                Ref("DelimiterGrammar"),
                Ref("StatementSegment"),
            ),
            terminators=[terminator],
        ),
        # There must be a trailing semicolon
        Ref("DelimiterGrammar"),
        Dedent,
    )


class ForInLoopSegment(BaseSegment):
    """FOR...IN...DO...END FOR statement.

    Covers both the cursor/RESULTSET loop and the counter loop.

    https://docs.snowflake.com/en/developer-guide/snowflake-scripting/loops#for-loop
    """

    type = "for_in_statement"

    match_grammar = Sequence(
        Sequence(
            Sequence(
                "FOR",
                Ref("LocalVariableNameSegment"),
                "IN",
                OneOf(
                    # Counter loop: FOR <var> IN [REVERSE] <start> TO <end>
                    Sequence(
                        Ref.keyword("REVERSE", optional=True),
                        Ref("ExpressionSegment"),
                        "TO",
                        Ref("ExpressionSegment"),
                    ),
                    # Cursor or RESULTSET loop
                    Ref("LocalVariableNameSegment"),
                ),
                OneOf("DO", "LOOP"),
            ),
            Indent,
            Ref("StatementSegment"),
        ),
        *_scripting_loop_body(
            Sequence(Ref("DelimiterGrammar"), "END", OneOf("FOR", "LOOP"))
        ),
        "END",
        OneOf("FOR", "LOOP"),
        Ref("ScriptingLoopLabelGrammar", optional=True),
        reset_terminators=True,
    )


class ScriptingWhileLoopSegment(BaseSegment):
    """WHILE...DO...END WHILE statement.

    https://docs.snowflake.com/en/sql-reference/snowflake-scripting/while
    """

    type = "while_loop_statement"

    match_grammar = Sequence(
        Sequence(
            Sequence(
                "WHILE",
                # The documented syntax requires the parenthesised condition.
                Bracketed(Ref("ExpressionSegment")),
                OneOf("DO", "LOOP"),
            ),
            Indent,
            Ref("StatementSegment"),
        ),
        *_scripting_loop_body(
            Sequence(Ref("DelimiterGrammar"), "END", OneOf("WHILE", "LOOP"))
        ),
        "END",
        OneOf("WHILE", "LOOP"),
        Ref("ScriptingLoopLabelGrammar", optional=True),
        reset_terminators=True,
    )


class ScriptingLoopSegment(BaseSegment):
    """LOOP...END LOOP statement.

    https://docs.snowflake.com/en/sql-reference/snowflake-scripting/loop
    """

    type = "loop_statement"

    match_grammar = Sequence(
        Sequence(
            "LOOP",
            Indent,
            Ref("StatementSegment"),
        ),
        *_scripting_loop_body(Sequence(Ref("DelimiterGrammar"), "END", "LOOP")),
        "END",
        "LOOP",
        Ref("ScriptingLoopLabelGrammar", optional=True),
        reset_terminators=True,
    )


class ScriptingRepeatLoopSegment(BaseSegment):
    """REPEAT...UNTIL...END REPEAT statement.

    https://docs.snowflake.com/en/sql-reference/snowflake-scripting/repeat
    """

    type = "repeat_loop_statement"

    match_grammar = Sequence(
        Sequence(
            "REPEAT",
            Indent,
            Ref("StatementSegment"),
        ),
        *_scripting_loop_body(Sequence(Ref("DelimiterGrammar"), "UNTIL")),
        "UNTIL",
        # The documented syntax requires the parenthesised condition.
        Bracketed(Ref("ExpressionSegment")),
        "END",
        "REPEAT",
        Ref("ScriptingLoopLabelGrammar", optional=True),
        reset_terminators=True,
    )


class ScriptingBreakStatementSegment(BaseSegment):
    """BREAK / CONTINUE statement for SQL scripting.

    https://docs.snowflake.com/en/sql-reference/snowflake-scripting/break
    https://docs.snowflake.com/en/sql-reference/snowflake-scripting/continue
    """

    type = "scripting_break_statement"

    match_grammar = Sequence(
        OneOf("BREAK", "CONTINUE", "ITERATE"),
        Ref("ScriptingLoopLabelGrammar", optional=True),
    )


class ScriptingCaseStatementSegment(BaseSegment):
    """A `CASE` statement for SQL scripting.

    Unlike the CASE expression, the branches of a CASE statement hold
    statements rather than expressions.

    https://docs.snowflake.com/en/sql-reference/snowflake-scripting/case
    """

    type = "scripting_case_statement"

    match_grammar = Sequence(
        "CASE",
        OptionallyBracketed(Ref("ExpressionSegment"), optional=True),
        Indent,
        AnyNumberOf(
            Sequence(
                "WHEN",
                Ref("ExpressionSegment"),
                "THEN",
                Indent,
                Ref("StatementSegment"),
                AnyNumberOf(
                    Sequence(
                        Ref("DelimiterGrammar"),
                        Ref("StatementSegment"),
                    ),
                    terminators=[
                        Sequence(
                            Ref("DelimiterGrammar"),
                            OneOf("WHEN", "ELSE", "END"),
                        ),
                    ],
                ),
                Ref("DelimiterGrammar"),
                Dedent,
            ),
            min_times=1,
            reset_terminators=True,
            terminators=[OneOf("ELSE", "END")],
        ),
        Sequence(
            "ELSE",
            Indent,
            Ref("StatementSegment"),
            AnyNumberOf(
                Sequence(
                    Ref("DelimiterGrammar"),
                    Ref("StatementSegment"),
                ),
                terminators=[
                    Sequence(Ref("DelimiterGrammar"), "END"),
                ],
            ),
            Ref("DelimiterGrammar"),
            Dedent,
            optional=True,
        ),
        Dedent,
        "END",
        Ref.keyword("CASE", optional=True),
        reset_terminators=True,
    )


class BindVariableSegment(BaseSegment):
    """A :VARIABLE_NAME expression."""

    type = "bind_variable"

    # allow_gaps=False so the colon and the variable name must be adjacent.
    # Otherwise, when this is reachable in general expressions, input like
    # `SET a = : WHERE id = 1` would parse `: WHERE` as a bind variable and
    # corrupt the statement structure instead of failing cleanly.
    match_grammar = Sequence(
        Ref("ColonPrefixSegment"),
        Ref("LocalVariableNameSegment"),
        allow_gaps=False,
    )


class ScriptingDeclareStatementSegment(BaseSegment):
    """A snowflake `Declare` statement for SQL scripting.

    https://docs.snowflake.com/en/sql-reference/snowflake-scripting/declare
    https://docs.snowflake.com/en/developer-guide/snowflake-scripting/variables
    """

    type = "scripting_declare_statement"
    match_grammar = Sequence(
        "DECLARE",
        Indent,
        Sequence(
            # Avoid BEGIN as a variable from the subsequent scripting block
            Ref("LocalVariableNameSegment", exclude=Ref.keyword("BEGIN")),
            OneOf(
                # Cursor assignment
                Sequence(
                    "CURSOR",
                    "FOR",
                    OneOf(Ref("LocalVariableNameSegment"), Ref("SelectableGrammar")),
                ),
                # Resultset assignment
                Sequence(
                    "RESULTSET",
                    Sequence(
                        OneOf(
                            "DEFAULT",
                            Ref("WalrusOperatorSegment"),
                        ),
                        Sequence("ASYNC", optional=True),
                        Bracketed(Ref("SelectClauseSegment"), optional=True),
                        optional=True,
                    ),
                ),
                # Exception assignment
                Sequence(
                    "EXCEPTION",
                    Bracketed(
                        Delimited(
                            Ref("ExceptionCodeSegment"), Ref("QuotedLiteralSegment")
                        )
                    ),
                ),
                # Typed variable declaration. The keyword-led branches above
                # must stay ahead of this one: CURSOR, RESULTSET and EXCEPTION
                # would otherwise match as a datatype and swallow the rest of
                # the declaration. The initializer is optional, so a typed
                # variable may be declared without a DEFAULT or assignment.
                Sequence(
                    Ref("DatatypeSegment"),
                    Sequence(
                        OneOf("DEFAULT", Ref("WalrusOperatorSegment")),
                        Ref("ExpressionSegment"),
                        optional=True,
                    ),
                ),
                # Untyped variable assignment
                Sequence(
                    OneOf("DEFAULT", Ref("WalrusOperatorSegment")),
                    Ref("ExpressionSegment"),
                ),
            ),
        ),
        AnyNumberOf(
            Sequence(
                Ref("DelimiterGrammar"),
                # Avoid BEGIN as a variable from the subsequent scripting block
                Ref("LocalVariableNameSegment", exclude=Ref.keyword("BEGIN")),
                OneOf(
                    # Cursor assignment
                    Sequence(
                        "CURSOR",
                        "FOR",
                        OneOf(
                            Ref("LocalVariableNameSegment"), Ref("SelectableGrammar")
                        ),
                    ),
                    # Resultset assignment
                    Sequence(
                        "RESULTSET",
                        Sequence(
                            OneOf(
                                "DEFAULT",
                                Ref("WalrusOperatorSegment"),
                            ),
                            Sequence("ASYNC", optional=True),
                            Bracketed(Ref("SelectClauseSegment"), optional=True),
                            optional=True,
                        ),
                    ),
                    # Exception assignment
                    Sequence(
                        "EXCEPTION",
                        Bracketed(
                            Delimited(
                                Ref("ExceptionCodeSegment"), Ref("QuotedLiteralSegment")
                            )
                        ),
                    ),
                    # Typed variable declaration. As in the first declaration
                    # above, the keyword-led branches must stay ahead of the
                    # datatype branch, and the initializer is optional.
                    Sequence(
                        Ref("DatatypeSegment"),
                        Sequence(
                            OneOf("DEFAULT", Ref("WalrusOperatorSegment")),
                            Ref("ExpressionSegment"),
                            optional=True,
                        ),
                    ),
                    # Untyped variable assignment
                    Sequence(
                        OneOf("DEFAULT", Ref("WalrusOperatorSegment")),
                        Ref("ExpressionSegment"),
                    ),
                ),
            ),
        ),
        Dedent,
        Ref("ScriptingBlockStatementSegment", optional=True),
    )


def _scripting_if_branch_body(terminators) -> AnyNumberOf:
    """One or more delimited statements for an IF/ELSEIF/ELSE branch.

    reset_terminators on each StatementSegment prevents the branch-level
    terminators (ELSEIF, ELSE, END IF) from leaking into nested expressions
    such as CASE … ELSE … END.
    """
    return AnyNumberOf(
        Sequence(
            Ref("StatementSegment", reset_terminators=True),
            Ref("DelimiterGrammar"),
        ),
        min_times=1,
        terminators=terminators,
    )


class ScriptingIfStatementSegment(BaseSegment):
    """A snowflake `If` statement for SQL scripting.

    https://docs.snowflake.com/en/sql-reference/snowflake-scripting/if
    """

    type = "scripting_if_statement"
    match_grammar = Sequence(
        Sequence(
            "IF",
            Bracketed(Ref("ExpressionSegment")),
            "THEN",
            Indent,
            _scripting_if_branch_body(
                ["ELSEIF", "ELSE", Sequence("END", "IF")],
            ),
            Dedent,
        ),
        AnyNumberOf(
            Sequence(
                "ELSEIF",
                Bracketed(Ref("ExpressionSegment")),
                "THEN",
                Indent,
                _scripting_if_branch_body(
                    ["ELSEIF", "ELSE", Sequence("END", "IF")],
                ),
                Dedent,
            ),
            terminators=[
                "ELSE",
                Sequence("END", "IF"),
            ],
        ),
        Sequence(
            Sequence(
                "ELSE",
                Indent,
                _scripting_if_branch_body(
                    [Sequence("END", "IF")],
                ),
                Dedent,
            ),
            optional=True,
        ),
        "END",
        "IF",
    )


class ScriptingRaiseStatementSegment(BaseSegment):
    """A snowflake `RAISE` statement for SQL scripting.

    https://docs.snowflake.com/en/sql-reference/snowflake-scripting/raise
    """

    type = "scripting_raise_statement"
    match_grammar = Sequence(
        "RAISE",
        # The exception name is omitted only when re-raising the exception
        # currently being handled from inside an exception handler.
        Ref("NakedIdentifierSegment", optional=True),
    )


class LambdaExpressionSegment(BaseSegment):
    """A lambda expression.

    https://docs.snowflake.com/en/user-guide/querying-semistructured#lambda-expressions
    """

    type = "lambda_function"
    match_grammar = Sequence(
        OneOf(
            Sequence(
                Ref("ParameterNameSegment"),
                Ref("DatatypeSegment", optional=True),
            ),
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("ParameterNameSegment"),
                        Ref("DatatypeSegment", optional=True),
                    )
                )
            ),
        ),
        Ref("LambdaArrowSegment"),
        Ref("ExpressionSegment"),
    )


class PasswordPolicyReferenceSegment(ansi.ObjectReferenceSegment):
    """Password Policy Reference."""

    type = "password_policy_reference"


class PasswordPolicyOptionsSegment(BaseSegment):
    """Password Policy Options."""

    type = "password_policy_options"

    match_grammar = AnySetOf(
        Sequence(
            "PASSWORD_MIN_LENGTH", Ref("EqualsSegment"), Ref("NumericLiteralSegment")
        ),
        Sequence(
            "PASSWORD_MAX_LENGTH", Ref("EqualsSegment"), Ref("NumericLiteralSegment")
        ),
        Sequence(
            "PASSWORD_MIN_UPPER_CASE_CHARS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "PASSWORD_MIN_LOWER_CASE_CHARS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "PASSWORD_MIN_NUMERIC_CHARS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "PASSWORD_MIN_SPECIAL_CHARS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "PASSWORD_MIN_AGE_DAYS", Ref("EqualsSegment"), Ref("NumericLiteralSegment")
        ),
        Sequence(
            "PASSWORD_MAX_AGE_DAYS", Ref("EqualsSegment"), Ref("NumericLiteralSegment")
        ),
        Sequence(
            "PASSWORD_MAX_RETRIES", Ref("EqualsSegment"), Ref("NumericLiteralSegment")
        ),
        Sequence(
            "PASSWORD_LOCKOUT_TIME_MINS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "PASSWORD_HISTORY", Ref("EqualsSegment"), Ref("NumericLiteralSegment")
        ),
        Ref("CommentEqualsClauseSegment"),
    )


class CreatePasswordPolicyStatementSegment(BaseSegment):
    """Create Password Policy Statement.

    As per https://docs.snowflake.com/en/sql-reference/sql/create-packages-policy
    """

    type = "create_password_policy_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "PASSWORD",
        "POLICY",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("PasswordPolicyReferenceSegment"),
        Ref("PasswordPolicyOptionsSegment", optional=True),
    )


class AlterPasswordPolicyStatementSegment(BaseSegment):
    """Alter Password Policy Statement.

    As per https://docs.snowflake.com/en/sql-reference/sql/alter-password-policy
    """

    type = "alter_password_policy_statement"

    match_grammar = Sequence(
        "ALTER",
        "PASSWORD",
        "POLICY",
        Ref("IfExistsGrammar", optional=True),
        Ref("PasswordPolicyReferenceSegment"),
        OneOf(
            Sequence(
                "RENAME",
                "TO",
                Ref("PasswordPolicyReferenceSegment"),
            ),
            Sequence(
                "SET",
                Ref("PasswordPolicyOptionsSegment"),
            ),
            Sequence("SET", Ref("TagEqualsSegment")),
            Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
            Sequence(
                "UNSET",
                AnySetOf(
                    "PASSWORD_MIN_LENGTH",
                    "PASSWORD_MAX_LENGTH",
                    "PASSWORD_MIN_UPPER_CASE_CHARS",
                    "PASSWORD_MIN_LOWER_CASE_CHARS",
                    "PASSWORD_MIN_NUMERIC_CHARS",
                    "PASSWORD_MIN_SPECIAL_CHARS",
                    "PASSWORD_MIN_AGE_DAYS",
                    "PASSWORD_MAX_AGE_DAYS",
                    "PASSWORD_MAX_RETRIES",
                    "PASSWORD_LOCKOUT_TIME_MINS",
                    "PASSWORD_HISTORY",
                    "COMMENT",
                ),
            ),
        ),
    )


class DropPasswordPolicyStatementSegment(BaseSegment):
    """Drop Password Policy Statement.

    As per https://docs.snowflake.com/en/sql-reference/sql/drop-password-policy
    """

    type = "drop_password_policy_statement"

    match_grammar = Sequence(
        "DROP",
        "PASSWORD",
        "POLICY",
        Ref("IfExistsGrammar", optional=True),
        Ref("PasswordPolicyReferenceSegment"),
    )


class SecretOptionsSegment(BaseSegment):
    """Secret Options.

    As per https://docs.snowflake.com/en/sql-reference/sql/create-secret
    """

    type = "secret_options"

    # Values may also be supplied via Snowflake Scripting bind variables,
    # e.g. SECRET_STRING = :my_variable
    # https://docs.snowflake.com/en/developer-guide/snowflake-scripting/variables#using-a-variable-in-a-sql-statement-binding
    _string_or_bind_variable = OneOf(
        Ref("QuotedLiteralSegment"), Ref("BindVariableSegment")
    )

    match_grammar = AnySetOf(
        Sequence(
            "API_AUTHENTICATION",
            Ref("EqualsSegment"),
            OneOf(Ref("ObjectReferenceSegment"), Ref("QuotedLiteralSegment")),
        ),
        Sequence(
            "OAUTH_SCOPES",
            Ref("EqualsSegment"),
            Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
        ),
        Sequence("OAUTH_REFRESH_TOKEN", Ref("EqualsSegment"), _string_or_bind_variable),
        Sequence(
            "OAUTH_REFRESH_TOKEN_EXPIRY_TIME",
            Ref("EqualsSegment"),
            _string_or_bind_variable,
        ),
        Sequence("ENABLED", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
        Sequence("USERNAME", Ref("EqualsSegment"), _string_or_bind_variable),
        Sequence("PASSWORD", Ref("EqualsSegment"), _string_or_bind_variable),
        Sequence("SECRET_STRING", Ref("EqualsSegment"), _string_or_bind_variable),
        Sequence("ALGORITHM", Ref("EqualsSegment"), "GENERIC"),
        Ref("CommentEqualsClauseSegment"),
    )


class CreateSecretStatementSegment(BaseSegment):
    """Create Secret Statement.

    As per https://docs.snowflake.com/en/sql-reference/sql/create-secret
    """

    type = "create_secret_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "SECRET",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        "TYPE",
        Ref("EqualsSegment"),
        OneOf(
            "OAUTH2",
            "CLOUD_PROVIDER_TOKEN",
            "PASSWORD",
            "GENERIC_STRING",
            "SYMMETRIC_KEY",
        ),
        Ref("SecretOptionsSegment", optional=True),
    )


class AlterSecretStatementSegment(BaseSegment):
    """Alter Secret Statement.

    As per https://docs.snowflake.com/en/sql-reference/sql/alter-secret
    """

    type = "alter_secret_statement"

    match_grammar = Sequence(
        "ALTER",
        "SECRET",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        "SET",
        Ref("SecretOptionsSegment"),
    )


class AlterNetworkRuleStatementSegment(BaseSegment):
    """Alter Network Rule Statement.

    As per https://docs.snowflake.com/en/sql-reference/sql/alter-network-rule
    """

    type = "alter_network_rule_statement"

    match_grammar = Sequence(
        "ALTER",
        "NETWORK",
        "RULE",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence(
                "SET",
                AnySetOf(
                    Sequence(
                        "VALUE_LIST",
                        Ref("EqualsSegment"),
                        Bracketed(
                            Delimited(Ref("QuotedLiteralSegment"), optional=True)
                        ),
                    ),
                    Ref("CommentEqualsClauseSegment"),
                ),
            ),
            Sequence("UNSET", Delimited(OneOf("VALUE_LIST", "COMMENT"))),
        ),
    )


class ExternalAccessIntegrationOptionsSegment(BaseSegment):
    """Options shared by `CREATE` and `ALTER EXTERNAL ACCESS INTEGRATION`."""

    type = "external_access_integration_options"

    match_grammar = AnySetOf(
        Sequence(
            "ALLOWED_NETWORK_RULES",
            Ref("EqualsSegment"),
            Bracketed(Delimited(Ref("ObjectReferenceSegment"))),
        ),
        Sequence(
            "ALLOWED_API_AUTHENTICATION_INTEGRATIONS",
            Ref("EqualsSegment"),
            OneOf(Bracketed(Delimited(Ref("ObjectReferenceSegment"))), "NONE"),
        ),
        Sequence(
            "ALLOWED_AUTHENTICATION_SECRETS",
            Ref("EqualsSegment"),
            OneOf(Bracketed(Delimited(Ref("ObjectReferenceSegment"))), "ALL", "NONE"),
        ),
        Sequence("ENABLED", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
        Ref("CommentEqualsClauseSegment"),
        min_times=1,
    )


class CreateExternalAccessIntegrationStatementSegment(BaseSegment):
    """A `CREATE EXTERNAL ACCESS INTEGRATION` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-external-access-integration
    """

    type = "create_external_access_integration_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "EXTERNAL",
        "ACCESS",
        "INTEGRATION",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Ref("ExternalAccessIntegrationOptionsSegment"),
    )


class AlterExternalAccessIntegrationStatementSegment(BaseSegment):
    """An `ALTER EXTERNAL ACCESS INTEGRATION` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-external-access-integration
    """

    type = "alter_external_access_integration_statement"

    match_grammar = Sequence(
        "ALTER",
        "EXTERNAL",
        "ACCESS",
        "INTEGRATION",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence(
                "SET",
                AnyNumberOf(
                    Ref("ExternalAccessIntegrationOptionsSegment"),
                    Ref("TagEqualsSegment"),
                    min_times=1,
                ),
            ),
            Sequence(
                "UNSET",
                Delimited(
                    OneOf(
                        "ALLOWED_NETWORK_RULES",
                        "ALLOWED_API_AUTHENTICATION_INTEGRATIONS",
                        "ALLOWED_AUTHENTICATION_SECRETS",
                        "COMMENT",
                        Sequence("TAG", Ref("TagReferenceSegment")),
                    ),
                ),
            ),
        ),
    )


class ComputePoolOptionsSegment(BaseSegment):
    """Options shared by `CREATE COMPUTE POOL` and `ALTER COMPUTE POOL ... SET`."""

    type = "compute_pool_options"

    match_grammar = AnySetOf(
        Sequence("MIN_NODES", Ref("EqualsSegment"), Ref("NumericLiteralSegment")),
        Sequence("MAX_NODES", Ref("EqualsSegment"), Ref("NumericLiteralSegment")),
        Sequence(
            "INSTANCE_FAMILY", Ref("EqualsSegment"), Ref("SingleIdentifierGrammar")
        ),
        Sequence("AUTO_RESUME", Ref("EqualsSegment"), Ref("BooleanLiteralGrammar")),
        Sequence(
            "AUTO_SUSPEND_SECS", Ref("EqualsSegment"), Ref("NumericLiteralSegment")
        ),
        Sequence("PLACEMENT_GROUP", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
        Sequence(
            "BACKUP_INSTANCE_FAMILIES",
            Ref("EqualsSegment"),
            Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
        ),
        Ref("CommentEqualsClauseSegment"),
        min_times=1,
    )


class CreateComputePoolStatementSegment(BaseSegment):
    """A `CREATE COMPUTE POOL` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-compute-pool
    """

    type = "create_compute_pool_statement"

    match_grammar = Sequence(
        "CREATE",
        "COMPUTE",
        "POOL",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Sequence("FOR", "APPLICATION", Ref("ObjectReferenceSegment"), optional=True),
        AnyNumberOf(
            Ref("ComputePoolOptionsSegment"),
            Sequence(
                "INITIALLY_SUSPENDED",
                Ref("EqualsSegment"),
                Ref("BooleanLiteralGrammar"),
            ),
            Ref("TagBracketedEqualsSegment"),
            min_times=1,
        ),
    )


class AlterComputePoolStatementSegment(BaseSegment):
    """An `ALTER COMPUTE POOL` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-compute-pool
    """

    type = "alter_compute_pool_statement"

    match_grammar = Sequence(
        "ALTER",
        "COMPUTE",
        "POOL",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            "SUSPEND",
            "RESUME",
            Sequence(
                "STOP",
                "ALL",
                Sequence(
                    "OF",
                    "TYPE",
                    Delimited(Ref("SingleIdentifierGrammar")),
                    optional=True,
                ),
            ),
            Sequence(
                "SET",
                AnyNumberOf(
                    Ref("ComputePoolOptionsSegment"),
                    Ref("TagEqualsSegment"),
                    min_times=1,
                ),
            ),
            Sequence(
                "UNSET",
                Delimited(
                    OneOf(
                        "AUTO_SUSPEND_SECS",
                        "AUTO_RESUME",
                        "PLACEMENT_GROUP",
                        "BACKUP_INSTANCE_FAMILIES",
                        "COMMENT",
                    ),
                ),
            ),
        ),
    )


class SessionPolicyOptionsSegment(BaseSegment):
    """Session Policy Options.

    As per https://docs.snowflake.com/en/sql-reference/sql/create-session-policy
    """

    type = "session_policy_options"

    match_grammar = AnySetOf(
        Sequence(
            "SESSION_IDLE_TIMEOUT_MINS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "SESSION_UI_IDLE_TIMEOUT_MINS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "SESSION_MAX_LIFESPAN_MINS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "SESSION_UI_MAX_LIFESPAN_MINS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        # Both role lists accept `('ALL')`, a list of role names, or an
        # empty list `()`.
        Sequence(
            "ALLOWED_SECONDARY_ROLES",
            Ref("EqualsSegment"),
            Bracketed(Delimited(Ref("QuotedLiteralSegment"), optional=True)),
        ),
        Sequence(
            "BLOCKED_SECONDARY_ROLES",
            Ref("EqualsSegment"),
            Bracketed(Delimited(Ref("QuotedLiteralSegment"), optional=True)),
        ),
        Ref("CommentEqualsClauseSegment"),
    )


class CreateSessionPolicyStatementSegment(BaseSegment):
    """Create Session Policy Statement.

    As per https://docs.snowflake.com/en/sql-reference/sql/create-session-policy
    """

    type = "create_session_policy_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "SESSION",
        "POLICY",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Ref("SessionPolicyOptionsSegment", optional=True),
    )


class AlterSessionPolicyStatementSegment(BaseSegment):
    """Alter Session Policy Statement.

    As per https://docs.snowflake.com/en/sql-reference/sql/alter-session-policy
    """

    type = "alter_session_policy_statement"

    match_grammar = Sequence(
        "ALTER",
        "SESSION",
        "POLICY",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence(
                "RENAME",
                "TO",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence("SET", Ref("TagEqualsSegment")),
            Sequence(
                "SET",
                Ref("SessionPolicyOptionsSegment"),
            ),
            Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
            Sequence(
                "UNSET",
                Delimited(
                    OneOf(
                        "SESSION_IDLE_TIMEOUT_MINS",
                        "SESSION_UI_IDLE_TIMEOUT_MINS",
                        "SESSION_MAX_LIFESPAN_MINS",
                        "SESSION_UI_MAX_LIFESPAN_MINS",
                        "ALLOWED_SECONDARY_ROLES",
                        "BLOCKED_SECONDARY_ROLES",
                        "COMMENT",
                    ),
                ),
            ),
        ),
    )


class CreateRowAccessPolicyStatementSegment(BaseSegment):
    """Create Row Access Policy.

    As per https://docs.snowflake.com/en/sql-reference/sql/create-row-access-policy
    """

    type = "create_row_access_policy_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("AlterOrReplaceGrammar", optional=True),
        "ROW",
        "ACCESS",
        "POLICY",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        "AS",
        Ref("FunctionParameterListGrammar"),
        "RETURNS",
        "BOOLEAN",
        Ref("FunctionAssignerSegment"),
        Ref("ExpressionSegment"),
        Ref(
            "CommentEqualsClauseSegment",
            optional=True,
        ),
    )


class AlterRowAccessPolicyStatmentSegment(BaseSegment):
    """Alter Row Access Policy Statement.

    As per https://docs.snowflake.com/en/sql-reference/sql/alter-row-access-policy
    """

    type = "alter_row_access_policy_statement"

    match_grammar = Sequence(
        "ALTER",
        "ROW",
        "ACCESS",
        "POLICY",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence(
                "SET",
                "BODY",
                Ref("FunctionAssignerSegment"),
                Ref("ExpressionSegment"),
            ),
            Sequence("SET", Ref("TagEqualsSegment")),
            Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
            Sequence(
                "SET", "COMMENT", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")
            ),
            Sequence("UNSET", "COMMENT"),
        ),
    )


class CreateAggregationPolicyStatementSegment(BaseSegment):
    """Create Aggregation Policy.

    As per https://docs.snowflake.com/en/sql-reference/sql/create-aggregation-policy
    """

    type = "create_aggregation_policy_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "AGGREGATION",
        "POLICY",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        "AS",
        Ref("FunctionParameterListGrammar"),
        "RETURNS",
        "AGGREGATION_CONSTRAINT",
        Ref("FunctionAssignerSegment"),
        Ref("ExpressionSegment"),
        Ref("CommentEqualsClauseSegment", optional=True),
    )


class AlterAggregationPolicyStatementSegment(BaseSegment):
    """Alter Aggregation Policy.

    As per https://docs.snowflake.com/en/sql-reference/sql/alter-aggregation-policy
    """

    type = "alter_aggregation_policy_statement"

    match_grammar = Sequence(
        "ALTER",
        "AGGREGATION",
        "POLICY",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence(
                "SET",
                "BODY",
                Ref("FunctionAssignerSegment"),
                Ref("ExpressionSegment"),
            ),
            Sequence("SET", Ref("TagEqualsSegment")),
            Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
            Sequence(
                "SET", "COMMENT", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")
            ),
            Sequence("UNSET", "COMMENT"),
        ),
    )


class CreateProjectionPolicyStatementSegment(BaseSegment):
    """Create Projection Policy.

    As per https://docs.snowflake.com/en/sql-reference/sql/create-projection-policy
    """

    type = "create_projection_policy_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "PROJECTION",
        "POLICY",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        "AS",
        Ref("FunctionParameterListGrammar"),
        "RETURNS",
        "PROJECTION_CONSTRAINT",
        Ref("FunctionAssignerSegment"),
        Ref("ExpressionSegment"),
        Ref("CommentEqualsClauseSegment", optional=True),
    )


class AlterProjectionPolicyStatementSegment(BaseSegment):
    """Alter Projection Policy.

    As per https://docs.snowflake.com/en/sql-reference/sql/alter-projection-policy
    """

    type = "alter_projection_policy_statement"

    match_grammar = Sequence(
        "ALTER",
        "PROJECTION",
        "POLICY",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence(
                "SET",
                "BODY",
                Ref("FunctionAssignerSegment"),
                Ref("ExpressionSegment"),
            ),
            Sequence("SET", Ref("TagEqualsSegment")),
            Sequence("UNSET", "TAG", Delimited(Ref("TagReferenceSegment"))),
            Sequence(
                "SET", "COMMENT", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")
            ),
            Sequence("UNSET", "COMMENT"),
        ),
    )


class CreateStorageLifecyclePolicyStatementSegment(BaseSegment):
    """A `CREATE STORAGE LIFECYCLE POLICY` statement.

    https://docs.snowflake.com/en/sql-reference/sql/create-storage-lifecycle-policy
    """

    type = "create_storage_lifecycle_policy_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "STORAGE",
        "LIFECYCLE",
        "POLICY",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        "AS",
        Ref("FunctionParameterListGrammar"),
        "RETURNS",
        "BOOLEAN",
        Ref("FunctionAssignerSegment"),
        Ref("ExpressionSegment"),
        Sequence(
            "ARCHIVE_TIER",
            Ref("EqualsSegment"),
            OneOf("COOL", "COLD"),
            optional=True,
        ),
        Sequence(
            "ARCHIVE_FOR_DAYS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
            optional=True,
        ),
        Ref("CommentEqualsClauseSegment", optional=True),
        Ref("TagBracketedEqualsSegment", optional=True),
    )


class AlterStorageLifecyclePolicyStatementSegment(BaseSegment):
    """An `ALTER STORAGE LIFECYCLE POLICY` statement.

    https://docs.snowflake.com/en/sql-reference/sql/alter-storage-lifecycle-policy
    """

    type = "alter_storage_lifecycle_policy_statement"

    match_grammar = Sequence(
        "ALTER",
        "STORAGE",
        "LIFECYCLE",
        "POLICY",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence(
                "SET",
                OneOf(
                    Sequence(
                        "BODY",
                        Ref("FunctionAssignerSegment"),
                        Ref("ExpressionSegment"),
                    ),
                    Sequence(
                        "ARCHIVE_TIER",
                        Ref("EqualsSegment"),
                        OneOf("COOL", "COLD"),
                    ),
                    Sequence(
                        "ARCHIVE_FOR_DAYS",
                        Ref("EqualsSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                    Sequence(
                        "COMMENT",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Ref("TagEqualsSegment"),
                ),
            ),
            Sequence(
                "UNSET",
                OneOf(
                    Delimited(
                        OneOf("ARCHIVE_FOR_DAYS", "COMMENT"),
                    ),
                    Sequence("TAG", Delimited(Ref("TagReferenceSegment"))),
                ),
            ),
        ),
    )


class AlterTagStatementSegment(BaseSegment):
    """A Snowflake Alter Tag Statement.

    As per https://docs.snowflake.com/en/sql-reference/sql/alter-tag
    """

    type = "alter_tag_statement"
    match_grammar = Sequence(
        "ALTER",
        "TAG",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence(
                "RENAME",
                "TO",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                OneOf(
                    "SET",
                    "UNSET",
                ),
                Delimited(
                    Sequence(
                        "MASKING",
                        "POLICY",
                        Ref("ParameterNameSegment"),
                    ),
                ),
            ),
            Sequence(
                "SET",
                AnySetOf(
                    Ref("TagAllowedValuesGrammar"),
                    Ref("TagPropagationGrammar"),
                    Ref("CommentEqualsClauseSegment"),
                    min_times=1,
                ),
            ),
            Sequence(
                "UNSET",
                OneOf("ALLOWED_VALUES", "PROPAGATE", "ON_CONFLICT", "COMMENT"),
            ),
            Sequence(OneOf("ADD", "DROP"), Ref("TagAllowedValuesGrammar")),
        ),
    )


class ExceptionBlockStatementSegment(BaseSegment):
    """A snowflake `EXCEPTION` handler section for SQL scripting.

    https://docs.snowflake.com/en/sql-reference/snowflake-scripting/exception
    """

    type = "exception_block_statement"

    # A single `WHEN ... THEN` handler and the statements it runs. The handler
    # body is a level of its own, below the `WHEN` that introduces it.
    _when_handler = Sequence(
        OneOf(
            Sequence(
                "WHEN",
                Ref("ObjectReferenceSegment"),
                AnyNumberOf(
                    Sequence(
                        "OR",
                        Ref("ObjectReferenceSegment"),
                    ),
                ),
                "THEN",
            ),
            Sequence(
                "WHEN",
                "OTHER",
                "THEN",
            ),
        ),
        Indent,
        Ref("StatementSegment"),
        AnyNumberOf(
            Sequence(
                Ref("DelimiterGrammar"),
                # Exclude ExceptionBlockStatementSegment to prevent greedy
                # consumption of the next EXCEPTION block as a statement body.
                Ref(
                    "StatementSegment",
                    exclude=Ref("ExceptionBlockStatementSegment"),
                ),
            ),
        ),
        Dedent,
    )

    match_grammar = Sequence(
        "EXCEPTION",
        Indent,
        # As in the oracle dialect, `AnyNumberOf(min_times=1)` isn't greedy
        # enough to pick up every handler, so match one and then any more.
        _when_handler,
        AnyNumberOf(
            Sequence(
                Ref("DelimiterGrammar"),
                _when_handler,
            ),
        ),
        Dedent,
    )


class DropIcebergTableStatementSegment(BaseSegment):
    """`DROP ICEBERG TABLE` statement.

    Snowflake syntax reference:
    https://docs.snowflake.com/en/sql-reference/sql/drop-table.html
    """

    type = "drop_iceberg_table_statement"
    match_grammar = Sequence(
        "DROP",
        "ICEBERG",
        "TABLE",
        Ref("IfExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
    )


class DropDynamicTableSegment(BaseSegment):
    """Drop dynamic table segment."""

    type = "drop_dynamic_table_segment"

    match_grammar = Sequence(
        "DROP",
        "DYNAMIC",
        "TABLE",
        Ref("IfExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
    )


class CreateAuthenticationPolicySegment(BaseSegment):
    """A Snowflake Create Authentication Policy Segment."""

    type = "create_authentication_policy_segment"

    match_grammar = Sequence(
        OneOf(
            Sequence(
                "CREATE",
                Ref("AlterOrReplaceGrammar", optional=True),
                "AUTHENTICATION",
                "POLICY",
                Ref("IfNotExistsGrammar", optional=True),
            ),
            Sequence("DEFINE", "AUTHENTICATION", "POLICY"),
        ),
        Ref("TableReferenceSegment"),
        AnySetOf(
            Sequence(
                "AUTHENTICATION_METHODS",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
            Sequence(
                "MFA_AUTHENTICATION_METHODS",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
            Sequence(
                "MFA_ENROLLMENT",
                Ref("EqualsSegment"),
                OneOf("REQUIRED", "OPTIONAL", Ref("QuotedLiteralSegment")),
            ),
            Sequence(
                "MFA_POLICY",
                Ref("EqualsSegment"),
                Bracketed(
                    AnySetOf(
                        Sequence(
                            "ALLOWED_METHODS",
                            Ref("EqualsSegment"),
                            Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
                        ),
                        Sequence(
                            "ENFORCE_MFA_ON_EXTERNAL_AUTHENTICATION",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                    ),
                ),
            ),
            Sequence(
                "CLIENT_TYPES",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
            Sequence(
                "SECURITY_INTEGRATIONS",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
            Ref("CommentEqualsClauseSegment"),
        ),
    )
