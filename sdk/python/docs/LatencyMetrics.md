# LatencyMetrics


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**avg_ms** | **float** |  | [optional] 
**p50_ms** | **float** |  | [optional] 
**p95_ms** | **float** |  | [optional] 
**p99_ms** | **float** |  | [optional] 
**total_checks** | **int** |  | 
**uptime_pct** | **float** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.latency_metrics import LatencyMetrics

# TODO update the JSON string below
json = "{}"
# create an instance of LatencyMetrics from a JSON string
latency_metrics_instance = LatencyMetrics.from_json(json)
# print the JSON string representation of the object
print(LatencyMetrics.to_json())

# convert the object into a dict
latency_metrics_dict = latency_metrics_instance.to_dict()
# create an instance of LatencyMetrics from a dict
latency_metrics_from_dict = LatencyMetrics.from_dict(latency_metrics_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


