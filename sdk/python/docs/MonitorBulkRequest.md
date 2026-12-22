# MonitorBulkRequest

One action over many monitors at once — every id must belong to the org (the router 404s otherwise; there is no partial application).  ``assign_group`` requires ``group_id`` (an explicit null ungroups); ``add_tag`` requires ``tags`` and merges them into each monitor's existing tags without duplicating.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action** | **str** |  | 
**group_id** | **int** |  | [optional] 
**monitor_ids** | **List[int]** |  | 
**tags** | **List[str]** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.monitor_bulk_request import MonitorBulkRequest

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorBulkRequest from a JSON string
monitor_bulk_request_instance = MonitorBulkRequest.from_json(json)
# print the JSON string representation of the object
print(MonitorBulkRequest.to_json())

# convert the object into a dict
monitor_bulk_request_dict = monitor_bulk_request_instance.to_dict()
# create an instance of MonitorBulkRequest from a dict
monitor_bulk_request_from_dict = MonitorBulkRequest.from_dict(monitor_bulk_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


