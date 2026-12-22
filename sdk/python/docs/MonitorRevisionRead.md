# MonitorRevisionRead

One recorded point in a monitor's configuration history.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**change_summary** | **str** |  | 
**changed_by_id** | **int** |  | 
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**monitor_id** | **int** |  | 
**snapshot** | **Dict[str, object]** |  | 
**version** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.monitor_revision_read import MonitorRevisionRead

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorRevisionRead from a JSON string
monitor_revision_read_instance = MonitorRevisionRead.from_json(json)
# print the JSON string representation of the object
print(MonitorRevisionRead.to_json())

# convert the object into a dict
monitor_revision_read_dict = monitor_revision_read_instance.to_dict()
# create an instance of MonitorRevisionRead from a dict
monitor_revision_read_from_dict = MonitorRevisionRead.from_dict(monitor_revision_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


