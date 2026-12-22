# AckLatencyStats

Nearest-rank percentiles of acknowledgement latency (minutes).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**acknowledged_count** | **int** |  | 
**p50_minutes** | **float** |  | 
**p90_minutes** | **float** |  | 

## Example

```python
from pulsegrid_sdk.models.ack_latency_stats import AckLatencyStats

# TODO update the JSON string below
json = "{}"
# create an instance of AckLatencyStats from a JSON string
ack_latency_stats_instance = AckLatencyStats.from_json(json)
# print the JSON string representation of the object
print(AckLatencyStats.to_json())

# convert the object into a dict
ack_latency_stats_dict = ack_latency_stats_instance.to_dict()
# create an instance of AckLatencyStats from a dict
ack_latency_stats_from_dict = AckLatencyStats.from_dict(ack_latency_stats_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


