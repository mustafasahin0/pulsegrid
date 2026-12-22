# MonitorBulkResult


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action** | **str** |  | 
**affected** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.monitor_bulk_result import MonitorBulkResult

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorBulkResult from a JSON string
monitor_bulk_result_instance = MonitorBulkResult.from_json(json)
# print the JSON string representation of the object
print(MonitorBulkResult.to_json())

# convert the object into a dict
monitor_bulk_result_dict = monitor_bulk_result_instance.to_dict()
# create an instance of MonitorBulkResult from a dict
monitor_bulk_result_from_dict = MonitorBulkResult.from_dict(monitor_bulk_result_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


