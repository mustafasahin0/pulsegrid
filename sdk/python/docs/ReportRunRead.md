# ReportRunRead

One generated run — built manually in the router (``summary`` is the parsed ``summary_json`` payload, not an ORM column).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**period_end** | **datetime** |  | 
**period_start** | **datetime** |  | 
**report_id** | **int** |  | 
**status** | **str** |  | 
**summary** | **Dict[str, object]** |  | 

## Example

```python
from pulsegrid_sdk.models.report_run_read import ReportRunRead

# TODO update the JSON string below
json = "{}"
# create an instance of ReportRunRead from a JSON string
report_run_read_instance = ReportRunRead.from_json(json)
# print the JSON string representation of the object
print(ReportRunRead.to_json())

# convert the object into a dict
report_run_read_dict = report_run_read_instance.to_dict()
# create an instance of ReportRunRead from a dict
report_run_read_from_dict = ReportRunRead.from_dict(report_run_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


