# AlertSilenceRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**created_by_id** | **int** |  | 
**ends_at** | **datetime** |  | 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**match_severity** | **str** |  | 
**monitor_id** | **int** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**reason** | **str** |  | 
**starts_at** | **datetime** |  | 
**suppressed_count** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.alert_silence_read import AlertSilenceRead

# TODO update the JSON string below
json = "{}"
# create an instance of AlertSilenceRead from a JSON string
alert_silence_read_instance = AlertSilenceRead.from_json(json)
# print the JSON string representation of the object
print(AlertSilenceRead.to_json())

# convert the object into a dict
alert_silence_read_dict = alert_silence_read_instance.to_dict()
# create an instance of AlertSilenceRead from a dict
alert_silence_read_from_dict = AlertSilenceRead.from_dict(alert_silence_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


