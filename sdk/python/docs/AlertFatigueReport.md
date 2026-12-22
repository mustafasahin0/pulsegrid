# AlertFatigueReport

Org-wide alert-fatigue analytics for the trailing window (V11.3).  Computed entirely from existing rows (incidents, incident updates, check results, on-call schedules/overrides) — no cache table.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**ack_latency** | [**AckLatencyStats**](AckLatencyStats.md) |  | 
**auto_resolved_fast_count** | **int** |  | 
**auto_resolved_fast_ratio** | **float** |  | 
**days** | **int** |  | 
**noisiest_monitors** | [**List[NoisiestMonitorStats]**](NoisiestMonitorStats.md) |  | 
**off_hours_incidents** | **int** |  | 
**resolved_count** | **int** |  | 
**timezone** | **str** |  | 
**total_incidents** | **int** |  | 
**users** | [**List[AlertFatigueUserStats]**](AlertFatigueUserStats.md) |  | 
**window_start** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.alert_fatigue_report import AlertFatigueReport

# TODO update the JSON string below
json = "{}"
# create an instance of AlertFatigueReport from a JSON string
alert_fatigue_report_instance = AlertFatigueReport.from_json(json)
# print the JSON string representation of the object
print(AlertFatigueReport.to_json())

# convert the object into a dict
alert_fatigue_report_dict = alert_fatigue_report_instance.to_dict()
# create an instance of AlertFatigueReport from a dict
alert_fatigue_report_from_dict = AlertFatigueReport.from_dict(alert_fatigue_report_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


