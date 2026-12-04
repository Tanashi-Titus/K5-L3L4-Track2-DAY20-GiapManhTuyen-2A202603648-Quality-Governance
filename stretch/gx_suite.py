from lib.db import STATUSES


def check(rows):
    """Nhận các hàng mẫu trong phạm vi Q03–Q05.
    Trả success boolean của GX Checkpoint.
    Xét cả số tiền sai kiểu và khóa ghép.
    Hai hàng trùng một khóa tạo 1 nhóm lỗi.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch3 s20–s31.
    """
    import great_expectations as gx
    import pandas as pd
    context=gx.get_context(mode="ephemeral")
    datasource=context.data_sources.add_pandas(name="orders_pandas")
    asset=datasource.add_dataframe_asset(name="orders")
    batch_definition=asset.add_batch_definition_whole_dataframe("orders_batch")
    suite=gx.ExpectationSuite(name="orders_quality")
    suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="customer_id"))
    suite.add_expectation(gx.expectations.ExpectColumnValuesToNotMatchRegex(column="customer_id",regex=r"^\s*$"))
    suite.add_expectation(gx.expectations.ExpectColumnValuesToBeOfType(column="amount_vnd",type_="int64"))
    suite.add_expectation(gx.expectations.ExpectColumnValuesToBeBetween(column="amount_vnd",min_value=1))
    suite.add_expectation(gx.expectations.ExpectColumnValuesToBeInSet(column="status",value_set=list(STATUSES)))
    suite.add_expectation(gx.expectations.ExpectCompoundColumnsToBeUnique(column_list=["order_id","source_seq"]))
    validation=context.validation_definitions.add(gx.ValidationDefinition(name="orders_checkpoint_validation",data=batch_definition,suite=suite))
    checkpoint=context.checkpoints.add(gx.Checkpoint(name="orders_checkpoint",validation_definitions=[validation]))
    result=checkpoint.run(batch_parameters={"dataframe":pd.DataFrame(rows)})
    return bool(result.success)
