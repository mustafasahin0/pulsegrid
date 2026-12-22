# AlertFatigueUserStats

One team member's page load inside the analysis window.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**email** | **str** |  | 
**full_name** | **str** |  | 
**off_hours_pages** | **int** |  | 
**pages_received** | **int** |  | 
**user_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.alert_fatigue_user_stats import AlertFatigueUserStats

# TODO update the JSON string below
json = "{}"
# create an instance of AlertFatigueUserStats from a JSON string
alert_fatigue_user_stats_instance = AlertFatigueUserStats.from_json(json)
# print the JSON string representation of the object
print(AlertFatigueUserStats.to_json())

# convert the object into a dict
alert_fatigue_user_stats_dict = alert_fatigue_user_stats_instance.to_dict()
# create an instance of AlertFatigueUserStats from a dict
alert_fatigue_user_stats_from_dict = AlertFatigueUserStats.from_dict(alert_fatigue_user_stats_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


